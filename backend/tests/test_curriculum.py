"""Curriculum coverage, independent evidence, sequencing and complete lesson flows."""

import json
import os
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import test_lessons as lesson_tests
from support.database import RolledBackDatabaseTest

from app.contracts.lessons import LessonStorageError
from app.domain.learning_ui import validate_card
from app.domain.lessons import (
    LessonAssessment,
    apply_assessment,
    lesson_criteria,
    phase_by_key,
    phase_target,
    review_lesson_card,
    skip_for_time,
    start_progress,
)
from app.domain.study_plan import CatalogEntry, Need, build_plan
from app.domain.vocabulary_suggestions import uses_term
from app.lib.seed_files import SeedError, load_lesson_seed, load_vocabulary_seed
from app.repositories.lessons import LessonRepository
from app.services.lessons.assessor import LessonAssessor
from app.services.lessons.catalog import LessonCatalog
from app.services.lessons.generator import GenerateRequest, LessonGenerator
from app.services.lessons.service import LessonService

FakeAssessor = lesson_tests.FakeAssessor

LIBRARY = load_lesson_seed()
NEW = [item for item in LIBRARY if item.track]
VOCABULARY = [item for item in NEW if item.track == "vocabulary"]
SPEC = next(item for item in VOCABULARY if item.title == "Defend a feasible proposal")


class CurriculumCoverageTests(unittest.TestCase):
    def test_full_curriculum_and_every_word_has_teaching_and_application(self):
        self.assertEqual(len(LIBRARY), 480)
        self.assertEqual(
            Counter(item.track for item in NEW),
            {
                "vocabulary": 128,
                "phrasal_verbs": 24,
                "expressions": 48,
                "precise_verbs": 32,
                "collocations": 32,
                "conversations": 96,
                "tone": 32,
                "grammar": 24,
                "challenges": 32,
            },
        )
        expected = {(item["term"], item["item_type"]) for item in load_vocabulary_seed()}
        teaching = {
            (word.term, word.item_type) for item in NEW if item.family == "grow" for word in item.vocabulary
        }
        application = {
            (word.term, word.item_type)
            for item in NEW
            if item.family == "roleplay"
            for word in item.vocabulary
        }
        self.assertEqual(teaching, expected)
        self.assertEqual(application, expected)
        for item in NEW:
            if item.track in ("vocabulary", "phrasal_verbs"):
                self.assertEqual(len(item.vocabulary), 5)
            if item.expressions:
                self.assertEqual(item.success.independent_distinct, len(item.expressions))
                self.assertEqual({word.term for word in item.vocabulary}, set(item.expressions))
            self.assertIn(item.level, ("B2", "C1"))

    def test_invalid_links_and_cycles_fail_before_startup(self):
        raw = SPEC.model_dump(exclude={"family", "vocabulary"})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "grow.json"
            raw["vocabulary"] = [{"term": "not-in-the-dictionary", "item_type": "word"}]
            path.write_text(json.dumps({"family": "grow", "description": "Test", "lessons": [raw]}))
            with self.assertRaisesRegex(SeedError, "unknown vocabulary reference"):
                load_lesson_seed(Path(directory))
            raw["vocabulary"] = []
            raw["prerequisites"] = [raw["id"]]
            path.write_text(json.dumps({"family": "grow", "description": "Test", "lessons": [raw]}))
            with self.assertRaisesRegex(SeedError, "Cyclic"):
                load_lesson_seed(Path(directory))

    def test_saved_word_meanings_are_authoritative_and_teaching_cannot_skip_targets(self):
        progress = start_progress(SPEC)
        card = validate_card(
            {"type": "vocabulary", "data": {"expression": "feasible", "meaning": "wrong sense"}}
        )
        checked = review_lesson_card(SPEC, progress, card)
        self.assertEqual(checked["data"]["meaning"], SPEC.vocabulary[0].definition)
        for _ in range(5):
            progress, _ = apply_assessment(SPEC, progress, LessonAssessment(answered=True), "I understand.")
        self.assertEqual(progress.phase_key, "meet", "all five meanings must be taught")
        self.assertEqual(skip_for_time(SPEC, progress, 10000).phase_key, "meet")
        progress = progress.model_copy(update={"introduced": list(SPEC.expressions)})
        progress, _ = apply_assessment(
            SPEC, progress, LessonAssessment(answered=True), "I can give an example."
        )
        self.assertEqual(progress.phase_key, "contrast")

    def test_meet_matches_loose_cards_and_cannot_trap_the_lesson(self):
        progress = start_progress(SPEC)
        first, second = SPEC.vocabulary[0], SPEC.vocabulary[1]
        card = validate_card(
            {"type": "vocabulary", "data": {"expression": f"{first.term} / {second.term}", "meaning": "x"}}
        )
        self.assertEqual(review_lesson_card(SPEC, progress, card)["data"]["expression"], first.term)
        taught = progress.model_copy(update={"introduced": [first.term]})
        self.assertEqual(review_lesson_card(SPEC, taught, card)["data"]["expression"], second.term)
        # A word the tutor never managed to card still lets the lesson move on eventually.
        for _ in range(2 * len(SPEC.vocabulary)):
            progress, _ = apply_assessment(SPEC, progress, LessonAssessment(answered=True), "I understand.")
        self.assertEqual(progress.phase_key, "contrast")

    def test_correlative_construction_and_split_phrasal_verbs(self):
        self.assertTrue(
            uses_term("It is not only useful but also affordable.", "not only... but also", "phrase")
        )
        self.assertFalse(uses_term("It is not only useful.", "not only... but also", "phrase"))
        self.assertTrue(uses_term("We put it off until Monday.", "put off", "phrasal_verb"))


class IndependentMasteryTests(unittest.TestCase):
    def check(self):
        return start_progress(SPEC).model_copy(
            update={"phase_index": 5, "expressions": list(SPEC.expressions)}
        )

    def use(self, progress, term, text, **fields):
        assessment = LessonAssessment(expressions_used=[term], new_sentence=True, independent=True, **fields)
        return apply_assessment(SPEC, progress, assessment, text)[0]

    def test_guided_use_does_not_fill_independent_criteria(self):
        progress = start_progress(SPEC).model_copy(update={"phase_index": 2})
        progress = self.use(progress, "feasible", "A smaller pilot would be feasible within this budget.")
        self.assertIn("feasible", progress.expressions)
        self.assertEqual(progress.independent_expressions, [])

    def test_lists_echoes_fabricated_terms_and_repeated_answers_do_not_count(self):
        progress = self.check()
        raw = LessonAssessment(expressions_used=list(SPEC.expressions), independent=True)
        progress, _ = apply_assessment(SPEC, progress, raw, ", ".join(SPEC.expressions))
        self.assertEqual(progress.phase.correct, 0)
        progress = self.use(progress, "feasible", "This budget would support a feasible pilot.")
        again = self.use(progress, "feasible", "This budget would support a feasible pilot.")
        self.assertEqual(again.phase.correct, 1)
        fabricated = self.use(again, "pragmatic", "I would begin with a smaller trial.")
        self.assertEqual(fabricated.independent_expressions, ["feasible"])

    def test_accuracy_alone_cannot_pass_without_independent_variety(self):
        progress = self.check()
        for number in range(8):
            progress = self.use(
                progress, "feasible", f"A feasible alternative is to trial option number {number}."
            )
        self.assertFalse(progress.complete)
        self.assertFalse(progress.passed)
        self.assertEqual(progress.check_accuracy, 1)

    def test_a_fresh_check_can_pass_all_targets_and_persist_its_evidence(self):
        progress = self.check()
        for number in range(8):
            term = SPEC.expressions[number % 5]
            progress = self.use(
                progress, term, f"In case {number}, our decision depends on {term} in this context."
            )
        self.assertTrue(progress.complete and progress.passed)
        self.assertEqual(set(progress.independent_expressions), set(SPEC.expressions))
        self.assertTrue(all(item.done for item in lesson_criteria(SPEC, progress) if item.id != "steps"))
        self.assertEqual(type(progress).model_validate_json(progress.model_dump_json()), progress)

    def test_unhelped_steps_cannot_show_vocabulary_answers(self):
        card = validate_card(
            {"type": "vocabulary", "data": {"expression": "feasible", "meaning": "possible"}}
        )
        self.assertIsInstance(review_lesson_card(SPEC, self.check(), card), str)

    def test_short_personal_lessons_leave_room_for_every_independent_target(self):
        short = SPEC.model_copy(update={"success": SPEC.success.model_copy(update={"uses": 3})})
        self.assertEqual(phase_target(short, phase_by_key("grow", "check")), 5)
        self.assertEqual(phase_target(short, phase_by_key("grow", "check"), "review"), 5)


class CurriculumFlowTests(unittest.TestCase):
    def test_every_new_lesson_and_review_can_finish_with_verified_success(self):
        # Deterministic assessor fixtures exercise every phase and threshold, not
        # provider language quality. Provider evidence is checked separately below.
        for spec in NEW:
            for kind in ("lesson", "review"):
                with self.subTest(spec.id, kind=kind):
                    progress = start_progress(spec, kind).model_copy(
                        update={"introduced": list(spec.expressions)}
                    )
                    for turn in range(90):
                        if progress.complete:
                            break
                        key = progress.phase_key
                        fields = {"answered": True, "new_sentence": True, "independent": True}
                        text = f"This is a new answer about situation {turn}."
                        if spec.family == "fix":
                            fields.update(required_uses=1, correct=1)
                        else:
                            term = spec.expressions[turn % len(spec.expressions)]
                            fields["expressions_used"] = [term]
                            text += f" I would explain the role of {term} in the decision."
                            if "..." in term:
                                text = f"In situation {turn}, it is not only useful but also practical."
                        if spec.family == "style":
                            fields["style_ok"] = True
                        if spec.family == "roleplay" and key == "roleplay":
                            fields["goals_achieved"] = list(range(len(spec.scenario.goals)))
                        progress, _ = apply_assessment(spec, progress, LessonAssessment(**fields), text)
                    self.assertTrue(
                        progress.complete and progress.passed, (spec.id, kind, progress.phase_key)
                    )

    def test_plans_fit_the_window_and_put_prerequisites_before_application(self):
        catalog = [
            CatalogEntry(item.id, item.family, tuple(item.patterns), item.sequence, tuple(item.prerequisites))
            for item in LIBRARY
        ]
        completed = frozenset([SPEC.id])
        plan = build_plan(catalog=catalog, needs=[Need("articles", 9)], completed=completed)
        self.assertEqual(plan[0].lesson_id, "articles")
        self.assertLess(len(plan), len(LIBRARY))
        self.assertNotIn(SPEC.id, [item.lesson_id for item in plan])
        positions = {item.lesson_id: item.position for item in plan}
        for item in plan:
            for required in next(spec for spec in LIBRARY if spec.id == item.lesson_id).prerequisites:
                self.assertTrue(required in completed or positions.get(required, 10000) < item.position)


class CurriculumProviderAndRunnerTests(unittest.IsolatedAsyncioTestCase):
    make = lesson_tests.RunnerTests.make

    async def test_assessor_rejects_a_tutor_provided_sentence(self):
        llm = Mock()
        llm.complete_json = AsyncMock(
            return_value={
                "answered": True,
                "new_sentence": True,
                "independent": True,
                "expressions_used": ["feasible"],
            }
        )
        answer = "A smaller trial would be feasible."
        assessment = await LessonAssessor(llm).assess(
            SPEC, start_progress(SPEC), tutor_text=f"Repeat: {answer}", learner_text=answer
        )
        self.assertFalse(assessment.new_sentence or assessment.independent)

    async def test_cards_record_all_introduced_targets_and_survive_resume(self):
        runner, store, _ = self.make(SPEC, FakeAssessor({"answered": True}))
        for word in SPEC.vocabulary:
            runner.on_reply_saved(
                [{"type": "vocabulary", "data": {"expression": word.term, "meaning": word.definition}}]
            )
        runner.on_learner_message(
            "I can now try these in a different situation.", "What would you recommend?"
        )
        await runner.drain()
        self.assertEqual(set(runner.progress.introduced), set(SPEC.expressions))
        self.assertEqual(
            set(store.save_progress.await_args.kwargs["state"]["progress"]["introduced"]),
            set(SPEC.expressions),
        )

    async def test_storage_failure_does_not_acknowledge_a_pass_and_retry_works(self):
        spec = next(item for item in LIBRARY if item.id == "subject-verb-agreement")
        progress = start_progress(spec).model_copy(update={"phase_index": 5})
        progress.phase.unhelped_uses = progress.phase.unhelped_correct = 5
        runner, store, send = self.make(
            spec, FakeAssessor(*[{"required_uses": 1, "correct": 1}] * 2), progress=progress
        )
        store.complete_attempt.side_effect = [LessonStorageError("unavailable"), None]
        runner.on_learner_message("She works every day.", "What does she do?")
        await runner.drain()
        self.assertFalse(runner.progress.complete)
        self.assertEqual(send.await_args.args[0]["assessment_status"], "error")
        self.assertFalse(any(call.args[0]["complete"] for call in send.await_args_list))
        runner.on_learner_message("She works every day.", "Please send the answer again.")
        await runner.drain()
        self.assertTrue(runner.progress.complete)

    async def test_completion_is_not_visible_to_the_tutor_before_commit(self):
        import asyncio

        spec = next(item for item in LIBRARY if item.id == "subject-verb-agreement")
        progress = start_progress(spec).model_copy(update={"phase_index": 5})
        progress.phase.unhelped_uses = progress.phase.unhelped_correct = 5
        runner, store, _ = self.make(
            spec, FakeAssessor({"required_uses": 1, "correct": 1}), progress=progress
        )
        committing, release = asyncio.Event(), asyncio.Event()

        async def delayed_commit(*args, **kwargs):
            committing.set()
            await release.wait()

        store.complete_attempt.side_effect = delayed_commit
        runner.on_learner_message("She works every day.", "What does she do?")
        await committing.wait()
        self.assertFalse(runner.state()["complete"])
        release.set()
        await runner.drain()
        self.assertTrue(runner.state()["complete"])

    async def test_generated_lessons_keep_vocabulary_and_independent_thresholds(self):
        llm = Mock()
        from app.contracts.llm import LlmJsonError

        llm.complete_json = AsyncMock(side_effect=LlmJsonError("offline"))
        generated = await LessonGenerator(llm).generate(
            GenerateRequest([SPEC], 20, "work", "challenging", [])
        )
        self.assertEqual(generated.vocabulary, SPEC.vocabulary)
        self.assertEqual(generated.success.independent_distinct, 5)

    async def test_plan_uses_lifetime_completion_instead_of_recent_history(self):
        store = Mock()
        store.progress_totals = AsyncMock(
            return_value={SPEC.id: {"attempts": 1, "completed": 1, "best": 100}}
        )
        store.replace_plan = AsyncMock()
        store.active_plan = AsyncMock(return_value=None)
        memory = Mock()
        memory.list_mistakes = AsyncMock(return_value=([], 0))
        service = LessonService(LessonCatalog(LIBRARY, store), store, memory, Mock())
        from datetime import date

        await service.build_plan(start_date=date(2026, 10, 24), per_day=3)
        ids = [item["lesson_id"] for item in store.replace_plan.await_args.kwargs["items"]]
        self.assertNotIn(SPEC.id, ids)


@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "Opt-in rolled-back PostgreSQL checks")
class CurriculumPostgresTests(RolledBackDatabaseTest):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.store = LessonRepository(self.factory)

    async def test_http_start_runner_completion_resume_review_and_plan(self):
        from datetime import date, timedelta
        from unittest.mock import patch
        from uuid import UUID

        import httpx

        from app.lib.tasks import TaskSupervisor
        from app.main import create_app
        from app.services.lessons.runner import LessonRunner

        store = self.store
        memory = Mock()
        memory.list_mistakes = AsyncMock(return_value=([], 0))
        service = LessonService(LessonCatalog(LIBRARY, store), store, memory, Mock())
        app = create_app()
        app.state.lesson_service = service

        class PerfectAssessor:
            async def assess(self, spec, progress, *, tutor_text, learner_text):
                used = [
                    word.term
                    for word in spec.vocabulary
                    if uses_term(learner_text, word.term, word.item_type)
                ]
                return LessonAssessment(
                    answered=True, new_sentence=True, independent=True, expressions_used=used
                )

        async def finish(session_id):
            attempt, spec = await service.attempt_for_session(UUID(session_id))
            runner = LessonRunner(
                spec=spec,
                attempt=attempt,
                tasks=TaskSupervisor(),
                assessor=PerfectAssessor(),
                repository=store,
                send=AsyncMock(),
                elapsed_seconds=lambda: 0,
            )
            if runner.progress.kind == "lesson":
                for word in spec.vocabulary:
                    runner.on_reply_saved(
                        [
                            {
                                "type": "vocabulary",
                                "data": {"expression": word.term, "meaning": word.definition},
                            }
                        ]
                    )
            for number in range(80):
                if runner.progress.complete:
                    break
                term = spec.expressions[number % len(spec.expressions)]
                runner.on_learner_message(
                    f"For example {number}, I would explain the importance of {term} in the decision.",
                    "What would you recommend?",
                )
                await runner.drain()
            self.assertTrue(runner.progress.complete and runner.progress.passed)
            return runner

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            detail = await client.get(f"/api/lessons/{SPEC.id}")
            self.assertEqual(detail.status_code, 200)
            self.assertEqual(len(detail.json()["vocabulary"]), 5)
            started = await client.post(f"/api/lessons/{SPEC.id}/attempts", json={})
            self.assertEqual(started.status_code, 201)
            session_id = started.json()["session_id"]
            await finish(session_id)
            resumed = await client.get(f"/api/lesson-attempts/by-session/{session_id}")
            self.assertTrue(resumed.json()["state"]["complete"])
            self.assertEqual(resumed.json()["state"]["percent"], 100)
            review = await store.review_for(SPEC.id)
            self.assertEqual(review["next_review_on"], date.today() + timedelta(days=1))
            reviewed = await client.post(f"/api/lessons/{SPEC.id}/attempts", json={"kind": "review"})
            await finish(reviewed.json()["session_id"])
            review = await store.review_for(SPEC.id)
            self.assertEqual(review["stage"], 2)
            self.assertEqual(review["next_review_on"], date.today() + timedelta(days=3))
            # A tiny history window must not erase lifetime mastery or reassign
            # the completed vocabulary unit in a new 30-day plan.
            await service.start("past-simple", "lesson", None)
            with patch("app.repositories.lessons.ATTEMPT_LIST_LIMIT", 1):
                overview = (await client.get("/api/lessons")).json()
                shown = next(item for item in overview["lessons"] if item["id"] == SPEC.id)
                self.assertGreaterEqual(shown["status"]["completed"], 1)
                built = await client.post("/api/study-plans", json={"per_day": 3})
                self.assertEqual(built.status_code, 201)
                planned = [
                    slot["lesson_id"]
                    for day in built.json()["plan"]["schedule"]
                    for slot in day["slots"]
                    if slot["kind"] == "new"
                ]
                self.assertNotIn(SPEC.id, planned)
