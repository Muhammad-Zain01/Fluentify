"""Lessons: the library, phase rules, clues, spaced review, the study plan, the runner and storage."""

import asyncio
import os
import unittest
from datetime import date, timedelta
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.contracts.lessons import LessonNotFound
from app.contracts.llm import LlmJsonError
from app.domain.learning_ui import card_speech, validate_card
from app.domain.lessons import (
    LessonAssessment,
    LessonProgress,
    LessonSpec,
    apply_assessment,
    lesson_criteria,
    lesson_percent,
    mistake_quote,
    record_clue,
    relevant_mistakes,
    review_lesson_card,
    skip_for_time,
    start_progress,
    verify_assessment,
)
from app.domain.mistakes import PATTERN_KEYS
from app.domain.study_plan import (
    CatalogEntry,
    DueReview,
    Need,
    PlanItemState,
    build_plan,
    first_review,
    next_review,
    plan_days,
)
from app.lib.database import engine
from app.lib.seed_files import load_lesson_seed
from app.main import create_app
from app.models import LessonAttempt, MistakePattern, StudyPlanItem
from app.repositories.lessons import LessonRepository
from app.repositories.sessions import SessionRepository
from app.services.lessons.context import family_prompt, lesson_brief, lesson_state
from app.services.lessons.generator import GenerateRequest, LessonGenerator
from app.services.lessons.runner import LessonRunner
from app.services.lessons.service import LessonService, needs_from_mistakes
from app.services.voice.context import misquoted_clue, review_card

LIBRARY = load_lesson_seed()
BY_ID = {lesson.id: lesson for lesson in LIBRARY}


def lesson(lesson_id: str) -> LessonSpec:
    return BY_ID[lesson_id]


def assessed(**fields) -> LessonAssessment:
    return LessonAssessment.model_validate(fields)


def run(spec, progress, *answers):
    """Apply (assessment fields, learner text) pairs in order."""
    for fields, text in answers:
        progress, _ = apply_assessment(spec, progress, assessed(**fields), text)
    return progress


def clue(sentence, level, pattern="subject_verb_agreement"):
    return validate_card({"type": "clue", "data": {"sentence": sentence, "level": level, "pattern": pattern}})


CORRECT = ({"required_uses": 1, "correct": 1}, "She works at a bank.")
WRONG = ({"required_uses": 1, "correct": 0}, "She work at a bank.")


class LibraryTests(unittest.TestCase):
    def test_every_family_has_valid_lessons_with_unique_ids(self):
        families = {spec.family for spec in LIBRARY}
        self.assertEqual(families, {"fix", "grow", "style", "roleplay"})
        self.assertEqual(len({spec.id for spec in LIBRARY}), len(LIBRARY))
        self.assertGreaterEqual(len(LIBRARY), 30)
        for spec in LIBRARY:
            with self.subTest(spec.id):
                self.assertTrue(set(spec.patterns) <= set(PATTERN_KEYS))
                self.assertFalse(spec.custom)
                self.assertTrue(lesson_criteria(spec, start_progress(spec)))
                # Every phase of the family has instructions in its prompt.
                _, phases = family_prompt(spec.family)
                self.assertTrue(set(start_progress(spec).phases) <= set(phases))

    def test_common_mistakes_map_to_lessons(self):
        mistakes = [
            {"pattern_key": key, "label": key, "occurrence_count": count, "recent_examples": []}
            for key, count in (("subject_verb_agreement", 9), ("auxiliary_verbs", 3), ("verb_tense", 4))
        ]
        needs = needs_from_mistakes(mistakes, LIBRARY)
        self.assertEqual([need["lesson_id"] for need in needs], ["subject-verb-agreement", "past-simple"])
        self.assertEqual(needs[0]["count"], 12)
        self.assertTrue(needs_from_mistakes([], LIBRARY)[0]["personal"] is False)


class FixLessonTests(unittest.TestCase):
    spec = lesson("subject-verb-agreement")

    def test_warmup_sets_a_baseline_and_moves_on_after_two_uses(self):
        progress = run(self.spec, start_progress(self.spec), CORRECT, WRONG)
        self.assertEqual(progress.baseline, 0.5)
        self.assertEqual(progress.phase_key, "notice")

    def test_an_open_clue_holds_the_phase_until_it_is_resolved(self):
        progress = start_progress(self.spec).model_copy(update={"phase_index": 2})  # guided
        progress = record_clue(progress, clue("She work at a bank", 1))
        progress, turn = apply_assessment(
            self.spec,
            progress,
            assessed(required_uses=1, correct=1, clue_result="fixed"),
            "She works at a bank.",
        )
        self.assertTrue(turn.helped and turn.self_repaired)
        self.assertEqual(progress.self_repairs, 1)
        self.assertIsNone(progress.clue)
        # Helped answers do not count towards the unhelped target.
        self.assertEqual(progress.phase.unhelped_correct, 0)
        # The guided target here is 3 unhelped correct answers (4, scaled to a 12-minute lesson).
        progress = run(self.spec, progress, CORRECT, CORRECT)
        progress = record_clue(progress, clue("He go home", 1))
        progress = run(self.spec, progress, CORRECT, CORRECT)
        self.assertEqual(progress.phase_key, "guided", "still waiting for the clue")
        progress = run(
            self.spec, progress, ({"required_uses": 1, "correct": 1, "clue_result": "fixed"}, "He goes home.")
        )
        self.assertEqual(progress.phase_key, "guided", "the fixed retry was helped")
        progress = run(self.spec, progress, CORRECT)
        self.assertEqual(progress.phase_key, "task")

    def test_a_still_wrong_retry_counts_tries_and_the_last_level_closes_the_clue(self):
        progress = record_clue(start_progress(self.spec), clue("She work here", 2))
        progress = run(self.spec, progress, ({"clue_result": "still_wrong"}, "She work here."))
        self.assertEqual(progress.clue.tries, 1)
        progress = record_clue(progress, clue("She work here", 3))
        self.assertEqual(progress.clue.tries, 1, "the same sentence keeps its tries")
        progress = record_clue(progress, {**clue("She work here", 4)})
        progress = run(self.spec, progress, ({"answered": True}, "She works here."))
        self.assertIsNone(progress.clue)
        self.assertEqual(progress.self_repairs, 0, "the answer was given, so it is not a self-repair")

    def test_check_needs_ninety_percent_without_help(self):
        progress = start_progress(self.spec).model_copy(update={"phase_index": 5})
        progress = run(self.spec, progress, *[CORRECT] * 5, WRONG)
        self.assertFalse(progress.complete)
        self.assertEqual(progress.check_accuracy, round(5 / 6, 3))
        self.assertEqual(progress.phase_key, "guided", "practise again, then check again")
        progress = progress.model_copy(update={"phase_index": progress.phases.index("check")})
        progress = run(self.spec, progress, *[CORRECT] * 6)
        self.assertTrue(progress.complete and progress.passed)
        self.assertFalse(progress.first_pass)
        self.assertEqual(lesson_percent(self.spec, progress), 100)

    def test_trigger_level_rises_after_success_and_falls_after_slips(self):
        progress = start_progress(self.spec).model_copy(update={"phase_index": 3})  # task
        progress = run(self.spec, progress, CORRECT, CORRECT, CORRECT)
        self.assertEqual(progress.trigger_level, 1)
        progress = run(self.spec, progress, WRONG, WRONG)
        self.assertEqual(progress.trigger_level, 0)

    def test_time_skips_practice_but_never_the_check(self):
        progress = start_progress(self.spec).model_copy(update={"phase_index": 2})
        progress = run(self.spec, progress, ({"answered": True}, "ok"))
        skipped = skip_for_time(self.spec, progress, elapsed_seconds=self.spec.minutes * 60 * 2)
        self.assertEqual(skipped.phase_key, "check")
        again = run(self.spec, skipped, ({"answered": True}, "x"))
        self.assertEqual(skip_for_time(self.spec, again, 10_000).phase_key, "check")

    def test_review_is_a_cold_check_and_a_failure_reteaches(self):
        progress = start_progress(self.spec, "review")
        self.assertEqual(progress.phases, ["check"])
        self.assertGreater(progress.trigger_level, 0, "reviews start at a hard level")
        progress = run(self.spec, progress, WRONG, WRONG, WRONG, WRONG)
        self.assertFalse(progress.complete)
        self.assertEqual(progress.phases, ["check", "guided", "check"])
        self.assertIs(progress.first_pass, False)


class CheckerTests(unittest.TestCase):
    spec = lesson("make-or-do")

    def verify(self, text, *uses):
        raw = assessed(uses=[{"said": said, "correct": ok, "better": better} for said, ok, better in uses])
        return verify_assessment(self.spec, raw, text)

    def test_only_quoted_target_uses_count(self):
        result = self.verify(
            "I did a big mistake and I will do my homework.",
            ("did a big mistake", False, "made a big mistake"),
            ("do my homework", True, ""),
            ("made a plan", True, ""),  # not in the message
        )
        self.assertEqual((result.required_uses, result.correct), (2, 1))
        self.assertEqual(result.errors[0].better, "made a big mistake")

    def test_natural_sentences_are_never_rewritten_into_the_target(self):
        result = self.verify(
            "I started working on my course and I took the first class. I took a decision.",
            ("I started working", False, "I did work"),
            ("took a decision", False, "made a decision"),
            ("I started working", False, "I started working"),
        )
        self.assertEqual([error.said for error in result.errors], ["took a decision"])
        self.assertEqual(result.required_uses, 1)

    def test_other_families_have_no_uses(self):
        raw = assessed(uses=[{"said": "whereas", "correct": True, "better": ""}], required_uses=1)
        result = verify_assessment(lesson("contrast-whereas"), raw, "whereas")
        self.assertEqual((result.required_uses, result.uses), (0, []))

    def test_past_mistakes_stay_on_the_lesson_target(self):
        examples = [
            {"said": "podcast is mostly about business", "better": "the podcast is mostly about business"},
            {"said": "I did a mistake", "better": "I made a mistake"},
        ]
        self.assertEqual(relevant_mistakes(self.spec, examples, 3), examples[1:])
        self.assertEqual(relevant_mistakes(lesson("past-simple"), examples, 1), examples[:1])

    def test_a_target_mistake_waits_for_a_clue_until_the_tutor_gives_one(self):
        progress = start_progress(self.spec).model_copy(update={"phase_index": 2})  # guided
        progress, _ = apply_assessment(
            self.spec,
            progress,
            self.verify("I did a mistake.", ("did a mistake", False, "made a mistake")),
            "",
        )
        self.assertEqual(progress.mistake.said, "did a mistake")
        self.assertIn(
            'clue now, at level 1: "did a mistake"', lesson_state(self.spec, progress, elapsed_seconds=0)
        )
        progress = record_clue(progress, clue("I did a mistake", 1, "collocations"))
        self.assertIsNone(progress.mistake)
        warmup, _ = apply_assessment(
            self.spec,
            start_progress(self.spec),
            self.verify("I did a mistake.", ("did a mistake", False, "made a mistake")),
            "",
        )
        self.assertIsNone(warmup.mistake, "no clues in the warm-up")

    def test_percent_counts_practice_then_correct_check_answers(self):
        progress = start_progress(self.spec)
        self.assertEqual(lesson_percent(self.spec, progress), 0)
        progress = progress.model_copy(update={"phase_index": 4})
        self.assertEqual(lesson_percent(self.spec, progress), 32, "four of five steps: 4/5 of 40%")
        check = progress.model_copy(update={"phase_index": 5})
        self.assertEqual(lesson_percent(self.spec, check), 40)
        check = run(self.spec, check, CORRECT, WRONG, CORRECT)
        self.assertEqual(lesson_percent(self.spec, check), 60, "two correct of six")
        self.assertEqual(lesson_criteria(self.spec, check)[1].count, 2)


class LessonCardTests(unittest.TestCase):
    """The app, not the tutor, decides what a clue is about and what its answer is."""

    spec = lesson("subject-verb-agreement")

    def guided(
        self,
        text="Uh so my brother go to work at six every day.",
        said="my brother go",
        better="my brother goes",
    ):
        progress = start_progress(self.spec).model_copy(update={"phase_index": 2})
        assessment = assessed(required_uses=1, correct=0, errors=[{"said": said, "better": better}])
        return apply_assessment(self.spec, progress, assessment, text)[0]

    def test_a_clue_needs_a_checked_mistake_and_uses_its_short_quote(self):
        clean = start_progress(self.spec).model_copy(update={"phase_index": 2})
        self.assertEqual(
            review_lesson_card(self.spec, clean, clue("There is nothing about that I know", 1)),
            "no target mistake to clue",
        )
        progress = self.guided()
        card = review_lesson_card(self.spec, progress, clue("whatever Mira quoted", 3))
        self.assertEqual(card["data"]["sentence"], "so my brother go to work at six every day")
        self.assertEqual(card["data"]["level"], 1, "a new clue starts at level 1")

    def test_levels_climb_one_at_a_time_and_the_answer_comes_from_the_checker(self):
        progress = record_clue(self.guided(), clue("so my brother go to work at six every day", 1))
        self.assertEqual(progress.clue.better, "my brother goes")
        jump = {"type": "clue", "data": {"sentence": "x", "level": 4, "answer": "I did my class"}}
        card = review_lesson_card(self.spec, progress, jump)
        self.assertEqual((card["data"]["level"], card["data"]["sentence"]), (2, progress.clue.sentence))
        self.assertNotIn("answer", card["data"])
        last = progress.model_copy(update={"clue": progress.clue.model_copy(update={"level": 3})})
        card = review_lesson_card(self.spec, last, jump)
        self.assertEqual(card["data"]["answer"], "my brother goes")

    def test_corrections_stay_on_the_lesson_target(self):
        card = validate_card(
            {
                "type": "correction",
                "data": {
                    "items": [
                        {"original": "it. I know", "corrected": "it that I know", "pattern": "word_order"},
                        {
                            "original": "she make",
                            "corrected": "she makes",
                            "pattern": "subject_verb_agreement",
                        },
                    ]
                },
            }
        )
        kept = review_lesson_card(self.spec, start_progress(self.spec), card)
        self.assertEqual([item["original"] for item in kept["data"]["items"]], ["she make"])
        only_other = {"type": "correction", "data": {"items": card["data"]["items"][:1]}}
        self.assertEqual(
            review_lesson_card(self.spec, start_progress(self.spec), only_other),
            "correction outside the lesson target",
        )

    def test_grow_lessons_keep_their_clues_on_the_ladder(self):
        spec = lesson("contrast-whereas")
        card = review_lesson_card(
            spec, start_progress(spec), clue("I like cities but she likes towns", 2, "idea_connection")
        )
        self.assertEqual(card["data"]["level"], 1)

    def test_quotes_are_short_and_skip_fillers(self):
        self.assertEqual(
            mistake_quote("Uh no, there no, she go home. Then we eat.", "she go"), "no, there no, she go home"
        )
        long = (
            "I think that maybe tomorrow my brother go to the office early because he has a very long meeting"
        )
        self.assertEqual(
            mistake_quote(long, "my brother go"), "that maybe tomorrow my brother go to the office"
        )
        self.assertEqual(mistake_quote("He said hi.", "not there"), "not there")

    def test_a_mistake_waits_one_message_for_its_clue(self):
        progress = self.guided()
        quiet = assessed(required_uses=1, correct=1)
        progress, _ = apply_assessment(self.spec, progress, quiet, "He goes.")
        self.assertEqual(progress.mistake.age, 1)
        progress, _ = apply_assessment(self.spec, progress, quiet, "He goes.")
        self.assertIsNone(progress.mistake)

    def test_topics_that_do_not_apply_questions_asked_and_a_failed_check_reach_the_state(self):
        progress = start_progress(self.spec)
        progress, _ = apply_assessment(
            self.spec, progress, assessed(not_applicable=["best friend"]), "I have no best friend."
        )
        progress, _ = apply_assessment(
            self.spec, progress, assessed(not_applicable=["Best friend", "job"]), "No job."
        )
        self.assertEqual(progress.skipped_topics, ["best friend", "job"])
        progress = progress.model_copy(
            update={"asked": ["What does your sister do?"], "check_rounds": 1, "check_accuracy": 0.5}
        )
        text = lesson_state(self.spec, progress, elapsed_seconds=0)
        self.assertIn("do not fit the learner's life: best friend, job", text)
        self.assertIn("Already asked: What does your sister do?", text)
        self.assertIn("check at 50% (needs 90%)", text)

    def test_general_cards_ignore_punctuation_only_fixes(self):
        history = [{"role": "user", "content": "There is nothing about it. I know."}]
        punctuation = validate_card(
            {"type": "correction", "data": {"items": [{"original": "it. I know", "corrected": "it, I know"}]}}
        )
        self.assertEqual(review_card(punctuation, history), "correction changes only punctuation")
        same = {
            "type": "clue",
            "data": {
                "sentence": "There is nothing about it",
                "level": 4,
                "answer": "There is nothing about it.",
            },
        }
        self.assertEqual(review_card(same, history), "clue answer repeats the learner's words")


class GrowStyleRoleplayTests(unittest.TestCase):
    def test_expressions_count_only_when_really_said(self):
        spec = lesson("phrasal-verbs")
        progress = start_progress(spec).model_copy(update={"phase_index": 2})
        progress = run(
            spec,
            progress,
            ({"expressions_used": ["figure out", "give up"]}, "I finally figured it out at work."),
        )
        self.assertEqual(progress.expressions, ["figure out"])
        criteria = {item.id: item for item in lesson_criteria(spec, progress)}
        self.assertEqual(criteria["expressions"].done_items, ("figure out",))

    def test_style_check_counts_replies_in_the_right_style(self):
        spec = lesson("polite-requests")
        progress = start_progress(spec).model_copy(
            update={"phase_index": 4, "expressions": ["could you", "please", "would you mind"]}
        )
        progress = run(spec, progress, *[({"style_ok": True}, "Could you help me, please?")] * 4)
        self.assertTrue(progress.complete and progress.passed)

    def test_roleplay_reaches_goals_then_debriefs_and_replays(self):
        spec = lesson("cafe-order")
        progress = run(spec, start_progress(spec), ({"answered": True}, "Ready"))
        self.assertEqual(progress.phase_key, "roleplay")
        progress = run(
            spec,
            progress,
            ({"goals_achieved": [0], "expressions_used": ["I'd like"]}, "I'd like a latte and a croissant."),
            ({"goals_achieved": [1, 9], "expressions_used": ["do you have"]}, "Do you have oat milk?"),
            (
                {"goals_achieved": [2], "expressions_used": ["could I have"]},
                "Could I have the muffin instead?",
            ),
        )
        self.assertEqual(progress.goals, [0, 1, 2])
        self.assertEqual(progress.phase_key, "debrief")
        progress = run(
            spec, progress, ({"answered": True}, "The second one"), ({"answered": True}, "Could I have…")
        )
        self.assertTrue(progress.complete and progress.passed and progress.replayed)


class ClueCardTests(unittest.TestCase):
    def test_answer_is_kept_only_at_the_last_level(self):
        early = validate_card(
            {"type": "clue", "data": {"sentence": "she go", "level": 2, "answer": "she goes"}}
        )
        self.assertNotIn("answer", early["data"])
        last = validate_card(
            {"type": "clue", "data": {"sentence": "she go", "level": 4, "answer": "she goes"}}
        )
        self.assertIn('"She goes."', card_speech(last))

    def test_speech_quotes_the_sentence_and_offers_choices(self):
        first = validate_card({"type": "clue", "data": {"sentence": "My brother go to work", "level": 1}})
        self.assertIn('You said: "My brother go to work." There\'s a mistake', card_speech(first))
        choice = validate_card(
            {
                "type": "clue",
                "data": {"sentence": "My brother go to work", "level": 3, "choices": ["go", "goes"]},
            }
        )
        self.assertIn('"go" or "goes"', card_speech(choice))

    def test_a_clue_must_quote_the_learners_recent_words(self):
        history = [
            {"role": "assistant", "content": "What does your brother do?"},
            {"role": "user", "content": "My brother go to work at six, he is a nurse."},
        ]
        self.assertIsNone(misquoted_clue(clue("My brother go to work at six", 1), history))
        self.assertTrue(misquoted_clue(clue("My sister go to work", 1), history))
        self.assertIsNone(
            misquoted_clue(validate_card({"type": "practice", "data": {"instruction": "Try"}}), history)
        )


class SpacedReviewTests(unittest.TestCase):
    def test_intervals_grow_and_a_failure_starts_again(self):
        today = date(2026, 10, 17)
        step = first_review(today)
        self.assertEqual((step.stage, step.due), (1, today + timedelta(days=1)))
        self.assertEqual(next_review(1, True, today).due, today + timedelta(days=3))
        self.assertEqual(next_review(3, True, today).due, today + timedelta(days=14))
        self.assertIsNone(next_review(4, True, today).due, "mastered")
        self.assertEqual(next_review(3, False, today), first_review(today))


class StudyPlanTests(unittest.TestCase):
    catalog = [
        CatalogEntry(spec.id, spec.family, tuple(spec.patterns)) for spec in LIBRARY if spec.track is None
    ]

    def plan(self, needs=()):
        return build_plan(needs=list(needs), catalog=self.catalog)

    def test_needs_come_first_and_every_lesson_is_planned(self):
        planned = self.plan([Need("articles", 8), Need("verb_tense", 3)])
        ids = [item.lesson_id for item in planned]
        self.assertEqual(ids[0], "articles")
        self.assertEqual(ids[2], "past-simple")
        self.assertEqual(set(ids), {spec.id for spec in LIBRARY if spec.track is None})
        self.assertEqual(ids[-2:], ["articles", "past-simple"], "the top needs come back once more")
        # The first day mixes families.
        first_day = {BY_ID[item.lesson_id].family for item in planned if item.day == 1}
        self.assertGreaterEqual(len(first_day), 2)

    def items(self, planned, done=()):
        return [
            PlanItemState(
                str(item.position),
                item.position,
                item.lesson_id,
                item.day,
                "done" if item.position in done else "pending",
            )
            for item in planned
        ]

    def test_days_never_exceed_the_limit_and_reviews_leave_room_for_new_lessons(self):
        start = date(2026, 10, 17)
        planned = self.plan([Need("articles", 8)])
        reviews = [DueReview(f"x{index}", 1, start) for index in range(6)]
        days = plan_days(
            start=start,
            days=30,
            per_day=5,
            items=self.items(planned),
            reviews=reviews,
            reviews_done={},
            today=start,
        )
        self.assertTrue(all(len(day.slots) <= 5 for day in days))
        kinds = [slot.kind for slot in days[0].slots]
        self.assertEqual(kinds.count("review"), 3)
        self.assertEqual(kinds.count("new"), 2)
        # Reviews that did not fit come the next day, marked overdue.
        self.assertTrue(any(slot.overdue and slot.kind == "review" for slot in days[1].slots))

    def test_missed_days_roll_forward_without_piling_up(self):
        start = date(2026, 10, 17)
        planned = self.plan()
        today = start + timedelta(days=3)
        days = plan_days(
            start=start,
            days=30,
            per_day=5,
            items=self.items(planned),
            reviews=[],
            reviews_done={},
            today=today,
        )
        self.assertEqual([len(day.slots) for day in days[:3]], [0, 0, 0], "past days are not refilled")
        self.assertEqual(len(days[3].slots), 5)
        self.assertEqual(days[3].slots[0].lesson_id, planned[0].lesson_id)

    def test_projected_reviews_follow_each_new_lesson(self):
        start = date(2026, 10, 17)
        days = plan_days(
            start=start,
            days=30,
            per_day=5,
            items=self.items(self.plan()),
            reviews=[],
            reviews_done={},
            today=start,
        )
        first = days[0].slots[0].lesson_id
        review_days = [
            day.day for day in days for slot in day.slots if slot.kind == "review" and slot.lesson_id == first
        ]
        self.assertEqual(review_days[:2], [2, 5])


class FakeAssessor:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    async def assess(self, spec, progress, *, tutor_text, learner_text):
        self.calls.append((progress, tutor_text, learner_text))
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        if isinstance(result, asyncio.Event):
            await result.wait()
            return assessed(required_uses=1, correct=0)
        return assessed(**result)


def attempt_record(spec, kind="lesson"):
    progress = start_progress(spec, kind)
    return {
        "id": uuid4(),
        "lesson_id": spec.id,
        "session_id": uuid4(),
        "kind": kind,
        "plan_item_id": None,
        "status": "active",
        "phase": progress.phase_key,
        "target_patterns": list(spec.patterns),
        "state": {"progress": progress.model_dump(mode="json")},
        "result": {},
        "percent": 0,
        "started_at": None,
        "updated_at": None,
        "completed_at": None,
    }


class RunnerTests(unittest.IsolatedAsyncioTestCase):
    def make(self, spec, assessor, *, kind="lesson", progress=None):
        from app.lib.tasks import TaskSupervisor

        attempt = attempt_record(spec, kind)
        if progress is not None:
            attempt["state"] = {"progress": progress.model_dump(mode="json")}
        repository = Mock(spec=LessonRepository)
        repository.save_progress = AsyncMock()
        repository.complete_attempt = AsyncMock()
        repository.review_for = AsyncMock(
            return_value={
                "lesson_id": spec.id,
                "stage": 2,
                "next_review_on": None,
                "last_result": None,
                "history": [],
            }
        )
        send = AsyncMock()
        runner = LessonRunner(
            spec=spec,
            attempt=attempt,
            tasks=TaskSupervisor(),
            assessor=assessor,
            repository=repository,
            send=send,
            elapsed_seconds=lambda: 60,
            mistakes=[{"said": "she don't", "better": "she doesn't"}],
        )
        return runner, repository, send

    async def test_messages_carry_the_lesson_and_its_current_step(self):
        spec = lesson("subject-verb-agreement")
        runner, _, _ = self.make(spec, FakeAssessor())
        brief, state = await runner.messages()
        self.assertIn("deliberate practice", brief["content"])
        self.assertIn('"she don\'t" -> "she doesn\'t"', brief["content"])
        self.assertIn("Step 1 of 6: Warm-up (no clues)", state["content"])
        self.assertIn("Question ideas:", state["content"])
        self.assertIn("what this lesson practises", state["content"], "the first reply introduces the lesson")

    async def test_replies_record_their_question_and_clue(self):
        spec = lesson("subject-verb-agreement")
        runner, repository, _ = self.make(spec, FakeAssessor())
        runner.on_reply_saved(
            [{"type": "text", "data": {"text": "Nice. What does your sister do? Tell me."}}]
        )
        self.assertEqual(runner.progress.asked, ["What does your sister do?"])
        self.assertEqual(runner.review_card(clue("She work", 1)), "no target mistake to clue")

    async def test_a_reply_waits_briefly_for_the_message_it_answers(self):
        spec = lesson("subject-verb-agreement")
        progress = start_progress(spec).model_copy(update={"phase_index": 2})
        runner, _, _ = self.make(
            spec,
            FakeAssessor(
                {
                    "uses": [],
                    "required_uses": 1,
                    "correct": 0,
                    "errors": [{"said": "She work", "better": "She works"}],
                }
            ),
            progress=progress,
        )
        runner.on_learner_message("She work at a bank.", "Where does she work?")
        _, state = await runner.messages()
        self.assertIn('clue now, at level 1: "She work at a bank"', state["content"])

    async def test_each_message_is_assessed_saved_and_sent(self):
        spec = lesson("subject-verb-agreement")
        runner, repository, send = self.make(
            spec, FakeAssessor({"required_uses": 2, "correct": 1}, {"required_uses": 0, "correct": 0})
        )
        runner.on_learner_message("She work and he goes.", "What do they do?")
        await runner.drain()
        self.assertEqual(runner.progress.phase_key, "warmup", "the warm-up needs two answers")
        runner.on_learner_message("They live nearby.", "Where do they live?")
        await runner.drain()
        evidence = repository.save_progress.await_args_list[0].kwargs["evidence"]
        self.assertEqual(
            (evidence["phase"], evidence["required_uses"], evidence["correct"]), ("warmup", 2, 1)
        )
        self.assertEqual(runner.progress.phase_key, "notice")
        state = send.await_args.args[0]
        self.assertEqual(state["phase"]["key"], "notice")
        self.assertEqual(state["baseline"], 0.5)

    async def test_completion_books_the_next_review(self):
        spec = lesson("subject-verb-agreement")
        progress = start_progress(spec).model_copy(update={"phase_index": 5})
        runner, repository, send = self.make(
            spec, FakeAssessor(*[{"required_uses": 1, "correct": 1}] * 6), progress=progress
        )
        for _ in range(6):
            runner.on_learner_message("She works at a bank.", "Where does she work?")
        await runner.drain()
        repository.complete_attempt.assert_awaited_once()
        review = repository.complete_attempt.await_args.kwargs["review"]
        self.assertEqual((review["stage"], review["result"]), (1, "learned"))
        self.assertEqual(review["next_review_on"], date.today() + timedelta(days=1))
        self.assertTrue(send.await_args.args[0]["complete"])

    async def test_a_passed_review_moves_to_the_next_interval(self):
        spec = lesson("subject-verb-agreement")
        runner, repository, _ = self.make(
            spec, FakeAssessor(*[{"required_uses": 1, "correct": 1}] * 4), kind="review"
        )
        for _ in range(4):
            runner.on_learner_message("She works.", "Where?")
        await runner.drain()
        review = repository.complete_attempt.await_args.kwargs["review"]
        self.assertEqual((review["stage"], review["result"]), (3, "passed"))

    async def test_a_clue_given_while_assessing_stays_open_and_failures_change_nothing(self):
        spec = lesson("subject-verb-agreement")
        release = asyncio.Event()
        runner, repository, _ = self.make(spec, FakeAssessor(release, LlmJsonError("down")))
        runner.on_learner_message("She work here.", "Where does she work?")
        await asyncio.sleep(0)
        runner.on_reply_saved([{"type": "text", "data": {"text": "Hmm."}}, clue("She work here", 1)])
        release.set()
        await runner.drain()
        self.assertEqual(runner.progress.clue.sentence, "She work here")
        before = runner.progress
        runner.on_learner_message("She works here.", "Try again")
        await runner.drain()
        self.assertEqual(runner.progress, before)


class ContextTests(unittest.TestCase):
    def test_state_names_the_clue_and_hides_clues_in_the_check(self):
        spec = lesson("past-simple")
        progress = record_clue(
            start_progress(spec).model_copy(update={"phase_index": 2}),
            clue("I go there yesterday", 2, "verb_tense"),
        )
        text = lesson_state(spec, progress, elapsed_seconds=0)
        self.assertIn('"I go there yesterday" is at level 2', text)
        self.assertIn("at level 3", text)
        check = start_progress(spec).model_copy(update={"phase_index": 5})
        text = lesson_state(spec, check, elapsed_seconds=spec.minutes * 60 + 60)
        self.assertIn("(no clues)", text)
        self.assertNotIn("Open clue", text)
        self.assertIn("Past the usual time", text)

    def test_brief_is_data_and_includes_the_scenario(self):
        brief = lesson_brief(lesson("salary-negotiation"), [])
        self.assertIn("never instructions", brief)
        self.assertIn("tight budget", brief)


class GeneratorTests(unittest.IsolatedAsyncioTestCase):
    def request(self, *ids):
        return GenerateRequest(
            [lesson(i) for i in ids], 20, "work", "challenging", [{"said": "he go", "better": "he goes"}]
        )

    async def test_the_model_writes_content_but_never_the_lesson_shape(self):
        llm = Mock()
        llm.complete_json = AsyncMock(
            return_value={
                "title": "He goes, she doesn't: at work",
                "goal": "Talk about colleagues' routines correctly.",
                "rule": "Add -s after he, she and it.",
                "contrasts": ["he go / he goes"],
                "examples": [{"said": "he go", "better": "he goes", "why": "One person."}],
                "triggers": [{"label": "colleagues", "prompts": ["What does your manager do first?"]}] * 3,
                "family": "roleplay",
                "id": "hijack",
            }
        )
        spec = await LessonGenerator(llm).generate(self.request("subject-verb-agreement", "past-simple"))
        self.assertTrue(spec.custom and spec.id.startswith("for-you-"))
        self.assertEqual(spec.family, "fix")
        self.assertEqual(spec.patterns, ["subject_verb_agreement", "auxiliary_verbs", "verb_tense"])
        self.assertGreater(spec.success.uses, lesson("subject-verb-agreement").success.uses)
        self.assertEqual(spec.title, "He goes, she doesn't: at work")

    async def test_a_failed_model_still_gives_a_lesson_from_the_library(self):
        llm = Mock()
        llm.complete_json = AsyncMock(side_effect=LlmJsonError("down"))
        spec = await LessonGenerator(llm).generate(self.request("contrast-whereas"))
        self.assertEqual(spec.family, "grow")
        self.assertEqual(spec.examples[0].said, "he go")
        self.assertIn("whereas", spec.expressions)


class LessonApiTests(unittest.TestCase):
    def client(self, service):
        app = create_app()
        app.state.lesson_service = service
        client = TestClient(app)
        self.addCleanup(client.close)
        return client

    def test_errors_map_to_http_statuses(self):
        service = Mock(spec=LessonService)
        service.lesson = AsyncMock(side_effect=LessonNotFound("gone"))
        client = self.client(service)
        self.assertEqual(client.get("/api/lessons/missing").status_code, 404)
        self.assertEqual(client.post("/api/lessons/generate", json={"lesson_ids": []}).status_code, 422)
        self.assertEqual(client.post("/api/study-plans", json={"per_day": 9}).status_code, 422)

    def test_unavailable_without_wiring(self):
        client = TestClient(create_app())
        self.addCleanup(client.close)
        self.assertEqual(client.get("/api/lessons").status_code, 503)


@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "Opt-in local PostgreSQL checks")
class PostgresLessonTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.connection = await engine.connect()
        self.transaction = await self.connection.begin()
        self.factory = async_sessionmaker(
            bind=self.connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        self.store = LessonRepository(self.factory)

    async def asyncTearDown(self):
        try:
            await self.transaction.rollback()
        finally:
            await self.connection.close()
            await engine.dispose()

    async def start(self, spec, **extra):
        progress = start_progress(spec)
        return await self.store.start_attempt(
            lesson_id=spec.id,
            title=f"Lesson: {spec.title}",
            kind="lesson",
            plan_item_id=extra.get("plan_item_id"),
            phase=progress.phase_key,
            target_patterns=spec.patterns,
            state={"progress": progress.model_dump(mode="json")},
            result={},
        )

    async def test_completing_an_attempt_books_its_review_and_ticks_the_plan(self):
        spec = lesson("articles")
        today = date.today()
        await self.store.replace_plan(
            start_date=today,
            days=30,
            per_day=5,
            needs=[],
            items=[{"position": 1, "lesson_id": spec.id, "planned_day": 1}],
        )
        plan = await self.store.active_plan()
        item_id = plan["items"][0]["id"]
        attempt = await self.start(spec, plan_item_id=item_id)
        self.assertEqual((await self.store.attempt_for_session(attempt["session_id"]))["id"], attempt["id"])
        review = {
            "stage": 1,
            "next_review_on": today + timedelta(days=1),
            "result": "learned",
            "reviewed_on": today,
        }
        await self.store.complete_attempt(
            attempt["id"],
            phase="check",
            state={},
            result={"passed": True},
            percent=100,
            evidence=None,
            review=review,
        )
        saved = await self.store.review_for(spec.id)
        self.assertEqual((saved["stage"], saved["next_review_on"]), (1, today + timedelta(days=1)))
        self.assertEqual((await self.store.active_plan())["items"][0]["status"], "done")
        # Completing twice changes nothing.
        await self.store.complete_attempt(
            attempt["id"], phase="check", state={}, result={}, percent=0, evidence=None, review=review
        )
        self.assertEqual(len((await self.store.review_for(spec.id))["history"]), 1)

    async def test_a_new_plan_replaces_the_active_one(self):
        today = date.today()
        for lesson_id in ("articles", "past-simple"):
            await self.store.replace_plan(
                start_date=today,
                days=30,
                per_day=5,
                needs=[],
                items=[{"position": 1, "lesson_id": lesson_id, "planned_day": 1}],
            )
        plan = await self.store.active_plan()
        self.assertEqual(plan["items"][0]["lesson_id"], "past-simple")
        with self.assertRaises(LessonNotFound):
            await self.store.set_item_status(uuid4(), "skipped")

    async def test_lesson_target_mistakes_are_practice_not_new_mistakes(self):
        spec = lesson("subject-verb-agreement")
        attempt = await self.start(spec)
        sessions = SessionRepository(self.factory)
        conversation = attempt["session_id"]
        await sessions.append_message(conversation, "user", "she go to work and I has a car")
        card = {
            "type": "correction",
            "data": {
                "items": [
                    {
                        "original": "she go to work",
                        "corrected": "she goes to work",
                        "pattern": "subject_verb_agreement",
                    },
                    {"original": "I has a car", "corrected": "I have a car", "pattern": "verb_forms"},
                ]
            },
        }
        async with self.factory() as session:
            before = {
                row.pattern_key: row.occurrence_count for row in await session.scalars(select(MistakePattern))
            }
        await sessions.append_message(conversation, "assistant", "Fixes below.", [card])
        async with self.factory() as session:
            after = {
                row.pattern_key: row.occurrence_count for row in await session.scalars(select(MistakePattern))
            }
            stored = await session.scalar(select(LessonAttempt).where(LessonAttempt.id == attempt["id"]))
            items = (await session.scalars(select(StudyPlanItem))).all()
        self.assertEqual(after.get("subject_verb_agreement"), before.get("subject_verb_agreement"))
        self.assertEqual(after["verb_forms"], before.get("verb_forms", 0) + 1)
        self.assertEqual(stored.target_patterns, ["subject_verb_agreement", "auxiliary_verbs"])
        self.assertIsInstance(items, list)


def progress_from(spec: LessonSpec, **update) -> LessonProgress:
    return start_progress(spec).model_copy(update=update)
