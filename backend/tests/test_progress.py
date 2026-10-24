"""Weekly progress reports: domain rules, collection, analysis, writing, pipeline, API and storage."""

import json
import os
import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.contracts.llm import LlmJsonError
from app.contracts.progress import (
    ConversationMessage,
    ProgressStorageError,
    ReportAlreadyRunning,
    SegmentKey,
)
from app.domain.progress import (
    SKILL_KEYS,
    AnalysedSegment,
    PastReport,
    SegmentAnalysis,
    SkillResult,
    aggregate,
    cefr_band,
    cefr_progress,
    clamp_cefr,
    displayed_cefr,
    filler_rate,
    overall_cefr,
    practice_words_used,
    segment_json_schema,
    skill_changes,
    text_metrics,
    vocabulary_variety,
    words,
)
from app.domain.progress_coaching import (
    REPORT_FORMAT_VERSION,
    REPORT_PROMPT_VERSION,
    ReportDraft,
    coaching_evidence,
    report_json_schema,
)
from app.lib.database import engine
from app.lib.llm.openrouter import OpenRouterLlm
from app.lib.prompts import PromptLoader
from app.lib.tasks import TaskSupervisor
from app.main import create_app
from app.models import ProgressReport
from app.repositories.progress import ProgressRepository
from app.repositories.sessions import SessionRepository
from app.repositories.vocabulary import VocabularyRepository
from app.services.progress.analyser import SegmentAnalyser, segment_prompt, segment_request
from app.services.progress.collector import build_week, correction_patterns, segment_session
from app.services.progress.pipeline import ProgressReportService, ReportStatusView
from app.services.progress.writer import ReportWriter, ReportWritingError, report_request

NOW = datetime(2026, 10, 15, 12, tzinfo=UTC)
SESSION = uuid4()


def message(sequence, role, content, *, session=SESSION, minutes=0, parts=None):
    return ConversationMessage(session, sequence, role, content, NOW - timedelta(minutes=minutes), parts)


def conversation(turns, *, session=SESSION, start=1):
    """Alternate learner and tutor messages for each learner text."""
    messages = []
    sequence = start
    for text in turns:
        messages.append(message(sequence, "user", text, session=session))
        messages.append(message(sequence + 1, "assistant", "Tell me more.", session=session))
        sequence += 2
    return messages


def judgement(score=60, cefr=4.2, note="Fine."):
    return {"score": score, "cefr": cefr, "note": note}


def analysis(**overrides):
    value = {
        "evidence": "high",
        "skills": {key: judgement() for key in SKILL_KEYS},
        "strengths": [{"skill": "vocabulary", "quote": "edge cases", "note": "Precise."}],
        "weaknesses": [
            {"skill": "naturalness", "quote": "front and part", "better": "frontend", "note": "Translated."}
        ],
        "mistakes": [
            {"pattern": "articles", "said": "a engineer", "better": "an engineer", "why": "Vowel sound."}
        ],
        "vocabulary_notes": [{"word": "edge cases", "note": "used well"}],
        "topics": ["work"],
        "summary": "Clear but translated phrasing.",
    }
    value.update(overrides)
    return value


LEARNER = ["I am a engineer and I handle edge cases in the front and part every day."]


def report_text(**overrides):
    value = {
        "summary": "Solid B2 week.",
        "skill_notes": {key: f"{key} note" for key in SKILL_KEYS},
        "priorities": [
            {
                "evidence_key": "pattern:articles",
                "title": "Use articles in descriptions",
                "rationale": "This recurring pattern affects everyday descriptions. Use familiar work topics to practise it.",
                "practice_steps": [
                    "Describe ten roles on your team using a or an.",
                    "Review the article in each sentence and retry without hints.",
                ],
                "minutes": 5,
                "target": {
                    "attempts": 10,
                    "successes": 8,
                    "criterion": "Choose a or an correctly in sentences without hints.",
                },
                "next_check": "Describe people in a different setting and check ten new sentences.",
            }
        ],
    }
    value.update(overrides)
    return value


class FakeLlm:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    async def complete_json(self, system_prompt, messages, schema, **options):
        self.calls.append({"system": system_prompt, "messages": messages, "schema": schema, **options})
        result = self.results.pop(0) if len(self.results) > 1 else self.results[0]
        if isinstance(result, Exception):
            raise result
        return result


class CefrTests(unittest.TestCase):
    def test_decimal_maps_to_level_and_progress(self):
        self.assertEqual((cefr_band(4.35).code, cefr_progress(4.35)), ("B2", 35))
        self.assertEqual((cefr_band(1.0).code, cefr_progress(1.0)), ("A1", 0))
        self.assertEqual(cefr_band(6.99).code, "C2")
        self.assertEqual(cefr_progress(4.999), 0, "rounds to 5.00, the start of C1")
        self.assertEqual((clamp_cefr(0.2), clamp_cefr(9)), (1.0, 6.99))

    def test_shown_level_changes_only_after_confirmation(self):
        def past(days, raw, shown):
            return PastReport(NOW - timedelta(days=days), raw, shown)

        self.assertEqual(displayed_cefr(4.6, NOW, []), 4.6)
        self.assertEqual(displayed_cefr(4.7, NOW, [past(1, 4.5, 4.5)]), 4.7, "same level moves freely")
        self.assertEqual(displayed_cefr(5.2, NOW, [past(1, 4.8, 4.8)]), 4.99, "first crossing is held")
        self.assertEqual(displayed_cefr(5.2, NOW, [past(1, 5.1, 4.99)]), 4.99, "too recent to confirm")
        self.assertEqual(displayed_cefr(5.2, NOW, [past(1, 5.1, 4.99), past(4, 5.05, 4.99)]), 5.2)
        self.assertEqual(displayed_cefr(3.8, NOW, [past(1, 4.2, 4.2)]), 4.0, "drops are held too")
        self.assertEqual(displayed_cefr(3.8, NOW, [past(5, 3.9, 4.0)]), 3.8)


class MetricTests(unittest.TestCase):
    def test_words_fillers_and_variety(self):
        self.assertEqual(words("I don’t KNOW, uh... it's fine"), ["i", "don't", "know", "uh", "it's", "fine"])
        self.assertEqual(filler_rate(["uh", "i", "um", "know"]), 50.0)
        self.assertEqual(filler_rate([]), 0.0)
        self.assertIsNone(vocabulary_variety([]))
        repetitive = vocabulary_variety(["the", "cat"] * 60)
        varied = vocabulary_variety([f"w{index}" for index in range(120)])
        self.assertLess(repetitive, varied)
        self.assertEqual(varied, 1.0)
        metrics = text_metrics(["Uh I work here.", "I like it"])
        self.assertEqual(
            (metrics.learner_messages, metrics.learner_words, metrics.words_per_message), (2, 7, 3.5)
        )

    def test_practice_words_match_whole_words_with_regular_endings(self):
        used = practice_words_used(
            ["I'm looking forward to it; we figured out the issue and she makes decisions."],
            ["look forward to", "figure out", "make", "decision", "out of", "go"],
        )
        self.assertEqual(used, ["look forward to", "figure out", "make", "decision"])


class SegmentAnalysisTests(unittest.TestCase):
    def test_values_are_clamped_and_every_skill_is_required(self):
        parsed = SegmentAnalysis.model_validate(
            analysis(skills={**{key: judgement() for key in SKILL_KEYS}, "grammar": judgement(140, 9.5)})
        )
        self.assertEqual((parsed.skills["grammar"].score, parsed.skills["grammar"].cefr), (100.0, 6.99))
        missing = {key: judgement() for key in SKILL_KEYS if key != "fluency"}
        with self.assertRaises(ValueError):
            SegmentAnalysis.model_validate(analysis(skills=missing))

    def test_verification_drops_unsaid_quotes_and_unknown_patterns(self):
        parsed = SegmentAnalysis.model_validate(
            analysis(
                strengths=[
                    {"skill": "vocabulary", "quote": "edge cases", "note": "ok"},
                    {"skill": "vocabulary", "quote": "never said", "note": "invented"},
                ],
                mistakes=[
                    {"pattern": "articles", "said": "a engineer", "better": "an engineer", "why": "x"},
                    {"pattern": "tenses", "said": "a engineer", "better": "x", "why": "unknown pattern"},
                    {"pattern": "articles", "said": "a apple", "better": "an apple", "why": "not said"},
                ],
            )
        ).verified(LEARNER)
        self.assertEqual([item.quote for item in parsed.strengths], ["edge cases"])
        self.assertEqual([item.said for item in parsed.mistakes], ["a engineer"])

    def test_schemas_are_strict(self):
        for schema in (segment_json_schema(), report_json_schema()):
            self.assertFalse(schema["additionalProperties"])
            self.assertEqual(schema["required"], list(schema["properties"]))
        skills = segment_json_schema()["properties"]["skills"]
        self.assertEqual(skills["required"], list(SKILL_KEYS))


class AggregateTests(unittest.TestCase):
    def segment(self, words, score, cefr, evidence="medium", **skills):
        judgements = {key: judgement(score, cefr) for key in SKILL_KEYS} | skills
        return AnalysedSegment(
            words,
            SegmentAnalysis.model_validate(analysis(evidence=evidence, skills=judgements)),
            SESSION,
        )

    def test_weighted_by_words_and_evidence_ignoring_missing_skills(self):
        scores = aggregate(
            [
                self.segment(300, 80, 5.0),
                self.segment(100, 40, 3.0, fluency=judgement(None, None)),
                self.segment(
                    1000, 10, 1.0, evidence="low", fluency=judgement(None, None), grammar=judgement(10, 1.0)
                ),
            ]
        )
        by_key = {skill.key: skill for skill in scores.skills}
        # Grammar: (80×300 + 40×100 + 10×500) / 900
        self.assertEqual(by_key["grammar"].score, round((80 * 300 + 40 * 100 + 10 * 500) / 900))
        self.assertEqual(by_key["fluency"].score, 80, "only the first segment scored fluency")
        self.assertEqual(by_key["grammar"].cefr, clamp_cefr((5.0 * 300 + 3.0 * 100 + 1.0 * 500) / 900))
        self.assertEqual(by_key["fluency"].cefr, 5.0)
        # The overall level is the mean of the five skill levels.
        self.assertEqual(scores.cefr, clamp_cefr((by_key["grammar"].cefr * 4 + 5.0) / 5))
        self.assertEqual(scores.top_patterns, [{"pattern": "articles", "label": "Articles", "count": 3}])

    def test_overall_level_needs_three_judged_skills(self):
        def results(*levels):
            return [SkillResult(f"s{index}", "S", None, level) for index, level in enumerate(levels)]

        self.assertEqual(overall_cefr(results(3.0, 4.0, 5.0, None, None)), 4.0)
        self.assertIsNone(overall_cefr(results(3.0, 4.0, None, None, None)))
        self.assertIsNone(overall_cefr([]))

    def test_no_evidence_gives_none_and_changes_need_both_sides(self):
        empty = aggregate([self.segment(100, None, None, evidence="low")])
        self.assertTrue(all(skill.score is None for skill in empty.skills))
        current = aggregate([self.segment(100, 62, 4.2)]).skills
        changes = skill_changes(
            current, [{"key": "grammar", "score": 58}, {"key": "vocabulary", "score": None}]
        )
        self.assertEqual((changes["grammar"], changes["vocabulary"], changes["fluency"]), (4, None, None))
        self.assertEqual(skill_changes(current, None)["grammar"], None)

    def test_report_priorities_resolve_only_verified_evidence(self):
        segment = AnalysedSegment(200, SegmentAnalysis.model_validate(analysis()).verified(LEARNER), SESSION)
        evidence = coaching_evidence([segment], previous_keys=set())
        text = ReportDraft.model_validate(report_text()).resolve(evidence)
        self.assertEqual(text.priorities[0].evidence.examples[0].quote, "a engineer")
        invalid = report_text()
        invalid["priorities"][0]["evidence_key"] = "invented"
        with self.assertRaisesRegex(ValueError, "supplied evidence"):
            ReportDraft.model_validate(invalid).resolve(evidence)


class CollectorTests(unittest.TestCase):
    def test_long_sessions_split_with_context_and_small_parts_merge(self):
        messages = conversation(["word " * 30 for _ in range(12)])
        segments = segment_session(messages, max_tokens=100)  # about 400 characters per segment
        self.assertGreater(len(segments), 1)
        self.assertTrue(all(len(segment.learner_texts) >= 3 for segment in segments))
        self.assertEqual(segments[0].context, [])
        self.assertEqual(segments[1].context, messages[messages.index(segments[1].messages[0]) - 2 :][:2])
        covered = [message for segment in segments for message in segment.messages]
        self.assertEqual(covered, messages, "every message is assessed exactly once")
        self.assertEqual(
            segment_session(conversation(["hi", "ok"]), max_tokens=6000), [], "too little evidence"
        )

    def test_week_metrics_corrections_and_evidence(self):
        card = {
            "type": "correction",
            "data": {
                "items": [
                    {"original": "a", "corrected": "b", "pattern": "articles"},
                    {"original": "c", "corrected": "d"},
                ]
            },
        }
        messages = conversation(
            [f"I really look forward to message {index}, uh, today." for index in range(20)]
        )
        messages.append(
            message(99, "assistant", "Fix below.", parts=[{"type": "text", "data": {"text": "x"}}, card])
        )
        week = build_week(
            messages,
            practice_terms=["look forward to", "figure out"],
            known_patterns={"articles"},
            max_segment_tokens=6000,
        )
        self.assertEqual(correction_patterns(messages), {"articles": 1})
        self.assertEqual(week.metrics["learner_messages"], 20)
        self.assertEqual((week.metrics["corrections"], week.metrics["repeat_mistakes"]), (1, 1))
        self.assertEqual(week.metrics["practice_words_used"], ["look forward to"])
        self.assertEqual(week.session_count, 1)
        self.assertFalse(week.enough_evidence, "20 messages but fewer than 300 words")
        long = build_week(
            conversation(["word " * 20] * 20),
            practice_terms=[],
            known_patterns=set(),
            max_segment_tokens=6000,
        )
        self.assertTrue(long.enough_evidence)


class AnalyserTests(unittest.IsolatedAsyncioTestCase):
    def make(self, llm, cached=None):
        store = Mock(spec=ProgressRepository)
        store.cached_segments = AsyncMock(return_value=cached or {})
        store.save_segment = AsyncMock()
        analyser = SegmentAnalyser(llm, store, model="m", prompt_version="v", concurrency=2, timeout=5)
        return analyser, store

    def segments(self):
        week = build_week(
            conversation(LEARNER * 3), practice_terms=[], known_patterns=set(), max_segment_tokens=6000
        )
        return week.segments

    async def test_calls_the_model_verifies_and_caches(self):
        llm = FakeLlm(analysis())
        analyser, store = self.make(llm)
        run = await analyser.analyse(self.segments())
        self.assertEqual((len(run.analysed), run.failed_words, run.cached), (1, 0, 0))
        call = llm.calls[0]
        self.assertEqual((call["model"], call["timeout"]), ("m", 5))
        self.assertIn("Conversation to assess:\nlearner: I am a engineer", call["messages"][0]["content"])
        self.assertNotIn("{{SKILLS}}", call["system"])
        store.save_segment.assert_awaited_once()
        self.assertEqual(
            store.save_segment.await_args.kwargs["analysis"]["mistakes"][0]["said"], "a engineer"
        )

    async def test_cached_segments_skip_the_model(self):
        segments = self.segments()
        llm = FakeLlm(LlmJsonError("should not be called"))
        analyser, _ = self.make(llm, cached={segments[0].key: analysis()})
        run = await analyser.analyse(segments)
        self.assertEqual((len(run.analysed), run.cached, llm.calls), (1, 1, []))
        self.assertEqual(run.analysed[0].session_id, segments[0].key.session_id)

    async def test_cached_quotes_are_reverified_against_the_segment(self):
        segments = self.segments()
        bad_cache = analysis(
            mistakes=[
                {
                    "pattern": "articles",
                    "said": "not in this conversation",
                    "better": "something else",
                    "why": "Bad cached evidence.",
                }
            ]
        )
        analyser, _ = self.make(FakeLlm(LlmJsonError("must not call")), cached={segments[0].key: bad_cache})
        run = await analyser.analyse(segments)
        self.assertEqual(run.analysed[0].analysis.mistakes, [])

    async def test_retries_once_then_reports_failed_words(self):
        llm = FakeLlm(LlmJsonError("cut off"), analysis())
        analyser, _ = self.make(llm)
        run = await analyser.analyse(self.segments())
        self.assertEqual((len(run.analysed), len(llm.calls)), (1, 2))
        llm = FakeLlm(LlmJsonError("down"))
        analyser, store = self.make(llm)
        run = await analyser.analyse(self.segments())
        self.assertEqual(run.analysed, [])
        self.assertEqual(run.failed_words, self.segments()[0].learner_words)
        store.save_segment.assert_not_awaited()

    def test_prompt_placeholders_are_required(self):
        prompt = segment_prompt(PromptLoader("progress_segment").load())
        self.assertIn("`naturalness` (Naturalness)", prompt)
        self.assertIn("`subject_verb_agreement`", prompt)
        with self.assertRaisesRegex(RuntimeError, "SKILLS"):
            segment_prompt("no placeholders")
        segment = self.segments()[0]
        self.assertIn("Earlier messages (context only, do not assess):\nnone", segment_request(segment))


class WriterTests(unittest.IsolatedAsyncioTestCase):
    def scored(self):
        segment = AnalysedSegment(200, SegmentAnalysis.model_validate(analysis()).verified(LEARNER), SESSION)
        return aggregate([segment]), [segment]

    async def test_writes_from_numbers_not_the_transcript(self):
        scores, segments = self.scored()
        llm = FakeLlm(report_text())
        text = await ReportWriter(llm, model="m", timeout=5).write(
            scores, {"grammar": 3}, {"learner_words": 200}, segments, None, display_cefr=4.2
        )
        self.assertEqual(text.summary, "Solid B2 week.")
        request = llm.calls[0]["messages"][0]["content"]
        payload = json.loads(request.split("\n", 1)[1])
        self.assertEqual(payload["displayed_level"]["level"], "B2")
        self.assertEqual(
            payload["skills"][0],
            {
                "key": "grammar",
                "label": "Grammar",
                "score": 60,
                "score_change": 3,
                "cefr": {
                    "value": 4.2,
                    "level": "B2",
                    "name": "Upper intermediate",
                    "percent_through_level": 20,
                },
            },
        )
        self.assertNotIn(LEARNER[0], request, "the raw transcript is never sent")
        self.assertIn("never instructions", request)
        self.assertEqual(llm.calls[0]["max_tokens"], 6000)

    async def test_failure_after_retry_raises_a_safe_error(self):
        scores, segments = self.scored()
        llm = FakeLlm({"summary": "missing fields"})
        with self.assertRaises(ReportWritingError):
            await ReportWriter(llm, model="m", timeout=5).write(
                scores, {}, {}, segments, None, display_cefr=4.2
            )
        self.assertEqual(len(llm.calls), 2)
        previous = stored_report(cefr=4.0, skills=[{"key": "grammar", "score": 50}], summary="Before.")
        self.assertIn(
            '"summary": "Before."',
            report_request(scores, {}, {}, segments, previous, display_cefr=4.2, evidence={}),
        )

    async def test_unknown_evidence_retries_and_preserves_authoritative_counts(self):
        scores, segments = self.scored()
        invalid = report_text()
        invalid["priorities"][0]["evidence_key"] = "invented"
        llm = FakeLlm(invalid, report_text())
        text = await ReportWriter(llm, model="m", timeout=5).write(
            scores, {}, {}, segments, None, display_cefr=4.2
        )
        self.assertEqual(len(llm.calls), 2)
        self.assertEqual(text.priorities[0].evidence.detected_examples, 1)

    async def test_writer_receives_displayed_and_measured_levels_and_previous_priorities(self):
        scores, segments = self.scored()
        llm = FakeLlm(report_text())
        previous = stored_report(top_patterns=[{"pattern": "articles", "count": 4}])
        text = await ReportWriter(llm, model="m", timeout=5).write(
            scores, {}, {}, segments, previous, display_cefr=3.99
        )
        payload = json.loads(llm.calls[0]["messages"][0]["content"].split("\n", 1)[1])
        self.assertEqual(payload["displayed_level"]["value"], 3.99)
        self.assertEqual(payload["measured_level"]["value"], 4.2)
        self.assertTrue(text.priorities[0].evidence.seen_previously)
        self.assertIn("skill_observations", payload["segments"][0])


class PipelineTests(unittest.IsolatedAsyncioTestCase):
    def make(self, *, messages, latest=None, running=None, history=(), analysed=None, failed_words=0):
        store = Mock(spec=ProgressRepository)
        store.running = AsyncMock(return_value=running)
        store.window_messages = AsyncMock(return_value=messages)
        store.latest_finished = AsyncMock(return_value=latest)
        store.start = AsyncMock(return_value=uuid4())
        store.get = AsyncMock(side_effect=lambda report_id: {"id": report_id, "status": "running"})
        store.finish = AsyncMock()
        store.history = AsyncMock(return_value=list(history))
        store.known_patterns_before = AsyncMock(return_value=set())
        store.prune_segments = AsyncMock()
        store.fail_running = AsyncMock(return_value=0)
        vocabulary = Mock(spec=VocabularyRepository)
        vocabulary.active_items = AsyncMock(return_value=[{"term": "edge case"}])
        analyser = Mock(spec=SegmentAnalyser)
        segments = (
            analysed
            if analysed is not None
            else [AnalysedSegment(400, SegmentAnalysis.model_validate(analysis()).verified(LEARNER), SESSION)]
        )
        analyser.analyse = AsyncMock(
            return_value=SimpleNamespace(analysed=segments, failed_words=failed_words, cached=0)
        )
        writer = Mock(spec=ReportWriter)
        writer.write = AsyncMock(
            return_value=ReportDraft.model_validate(report_text()).resolve(
                coaching_evidence(segments, previous_keys=set())
            )
        )
        tasks = TaskSupervisor()
        service = ProgressReportService(
            store, vocabulary, analyser, writer, tasks, model="m", segment_tokens=6000, clock=lambda: NOW
        )
        return service, store, tasks

    def week(self):
        return conversation([f"{LEARNER[0]} Sentence {index}." for index in range(20)])

    async def test_unchanged_week_returns_the_latest_report(self):
        messages = self.week()
        latest = stored_report(prompt_version=REPORT_PROMPT_VERSION)
        service, store, _ = self.make(messages=messages, latest=latest)
        outcome = await service.refresh()
        self.assertEqual((outcome.started, outcome.report), (False, latest))
        store.start.assert_not_awaited()

    async def test_only_one_report_runs_at_a_time(self):
        service, _, _ = self.make(messages=[], running={"id": uuid4()})
        with self.assertRaises(ReportAlreadyRunning):
            await service.refresh()

    async def test_unchanged_practice_regenerates_outdated_format_prompt_or_model(self):
        for overrides in [{"format_version": 1}, {"prompt_version": "old"}, {"model": "old"}]:
            with self.subTest(overrides=overrides):
                latest = (
                    stored_report(prompt_version=REPORT_PROMPT_VERSION, **overrides)
                    if "prompt_version" not in overrides
                    else stored_report(**overrides)
                )
                service, store, tasks = self.make(messages=self.week(), latest=latest)
                outcome = await service.refresh()
                await tasks.close()
                self.assertTrue(outcome.started)
                self.assertEqual(store.finish.await_args.args[1]["priorities"][0]["target"]["successes"], 8)

    async def test_refresh_runs_in_the_background_and_saves_the_numbers(self):
        service, store, tasks = self.make(
            messages=self.week(),
            history=[
                {
                    "completed_at": NOW - timedelta(days=7),
                    "top_patterns": [],
                    "priorities": [],
                    "cefr": 4.1,
                    "display_cefr": 4.1,
                    "skills": [{"key": "grammar", "score": 55}],
                    "summary": "Before.",
                }
            ],
        )
        outcome = await service.refresh()
        self.assertTrue(outcome.started)
        await tasks.close()
        report_id, result = store.finish.await_args.args
        self.assertEqual(report_id, outcome.report["id"])
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["cefr"], 4.2)
        self.assertEqual(result["display_cefr"], 4.2)
        grammar = result["skills"][0]
        self.assertEqual((grammar["score"], grammar["change"], grammar["note"]), (60, 5, "grammar note"))
        self.assertEqual(result["summary"], "Solid B2 week.")
        self.assertEqual((result["learner_messages"], result["session_count"]), (20, 1))
        self.assertEqual(result["last_message_at"], NOW)
        store.start.assert_awaited_once_with(
            period_start=NOW - timedelta(days=7),
            period_end=NOW,
            model="m",
            prompt_version=REPORT_PROMPT_VERSION,
            format_version=REPORT_FORMAT_VERSION,
        )

    async def test_too_little_practice_is_insufficient_without_llm_calls(self):
        service, store, tasks = self.make(messages=conversation(["Hi there"] * 5))
        await service.refresh()
        await tasks.close()
        self.assertEqual(store.finish.await_args.args[1]["status"], "insufficient")
        service._analyser.analyse.assert_not_awaited()

    async def test_too_much_unanalysed_text_fails_safely(self):
        service, store, tasks = self.make(messages=self.week(), failed_words=10_000)
        await service.refresh()
        await tasks.close()
        result = store.finish.await_args.args[1]
        self.assertEqual(result["status"], "failed")
        self.assertIn("Not enough of your week", result["error"])
        service, store, tasks = self.make(messages=self.week())
        service._writer.write.side_effect = RuntimeError("boom with secret details")
        await service.refresh()
        await tasks.close()
        result = store.finish.await_args.args[1]
        self.assertEqual(
            result, {"status": "failed", "error": "The report could not be generated. Please try again."}
        )

    async def test_status_reports_running_and_failed_attempts(self):
        service, store, _ = self.make(messages=[], latest={"id": 1})
        for attempt, running, failed in (
            ({"status": "running"}, True, False),
            ({"status": "failed"}, False, True),
            ({"status": "completed"}, False, False),
            (None, False, False),
        ):
            store.latest_attempt = AsyncMock(return_value=attempt)
            view = await service.status()
            self.assertEqual(
                (view.latest, view.running is not None, view.failed is not None), ({"id": 1}, running, failed)
            )

    async def test_recover_marks_interrupted_reports(self):
        service, store, _ = self.make(messages=[])
        await service.recover()
        store.fail_running.assert_awaited_once()


class OpenRouterJsonTests(unittest.IsolatedAsyncioTestCase):
    def client(self, finish_reason="stop", content='{"ok": true}'):
        choice = SimpleNamespace(
            message=SimpleNamespace(content=content, refusal=None), finish_reason=finish_reason
        )
        create = AsyncMock(return_value=SimpleNamespace(choices=[choice]))
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))), create

    async def test_model_and_max_tokens_are_passed_and_cut_off_answers_rejected(self):
        client, create = self.client()
        llm = OpenRouterLlm(client)
        self.assertEqual(
            await llm.complete_json("s", [], {}, schema_name="x", model="openai/gpt-6-luna", max_tokens=99),
            {"ok": True},
        )
        self.assertEqual(
            (create.await_args.kwargs["model"], create.await_args.kwargs["max_tokens"]),
            ("openai/gpt-6-luna", 99),
        )
        await llm.complete_json("s", [], {}, schema_name="x")
        self.assertNotIn("max_tokens", create.await_args.kwargs)
        client, _ = self.client(finish_reason="length")
        with self.assertRaisesRegex(LlmJsonError, "cut off"):
            await OpenRouterLlm(client).complete_json("s", [], {}, schema_name="x")


def stored_report(**overrides):
    record = {
        "id": uuid4(),
        "status": "completed",
        "period_start": NOW - timedelta(days=7),
        "period_end": NOW,
        "last_message_at": NOW,
        "session_count": 3,
        "learner_messages": 40,
        "learner_words": 900,
        "cefr": 4.35,
        "display_cefr": 4.35,
        "skills": [
            {"key": "grammar", "label": "Grammar", "score": 62, "cefr": 4.2, "change": 3, "note": "Good."}
        ],
        "metrics": {"filler_rate": 2.5},
        "top_patterns": [],
        "summary": "Solid.",
        "format_version": REPORT_FORMAT_VERSION,
        "priorities": [],
        "level_note": "Keep going.",
        "strengths": [],
        "focus_areas": [],
        "next_steps": [],
        "model": "m",
        "prompt_version": "v",
        "error": None,
        "created_at": NOW,
        "completed_at": NOW,
    }
    record.update(overrides)
    return record


class ProgressApiTests(unittest.TestCase):
    def make_client(self):
        app = create_app()
        service = Mock(spec=ProgressReportService)
        app.state.progress_service = service
        client = TestClient(app)
        self.addCleanup(client.close)
        return client, service

    def test_latest_explains_the_level(self):
        client, service = self.make_client()
        service.status = AsyncMock(return_value=ReportStatusView(stored_report(), None, None))
        response = client.get("/api/progress/reports/latest")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        body = response.json()
        self.assertEqual(body["running"], None)
        self.assertEqual(
            body["latest"]["level"],
            {
                "value": 4.35,
                "code": "B2",
                "name": "Upper intermediate",
                "progress": 35,
                "next_code": "C1",
                "next_name": "Advanced",
            },
        )
        self.assertNotIn("model", body["latest"])
        self.assertEqual(body["latest"]["format_version"], REPORT_FORMAT_VERSION)
        self.assertEqual(body["latest"]["priorities"], [])
        grammar = body["latest"]["skills"][0]
        self.assertEqual(
            (grammar["level"]["code"], grammar["level"]["progress"], grammar["level"]["next_code"]),
            ("B2", 20, "C1"),
        )
        running = stored_report(status="running", display_cefr=None, cefr=None)
        failed = stored_report(
            status="failed", display_cefr=None, cefr=None, error="Not enough of your week could be analysed."
        )
        service.status = AsyncMock(return_value=ReportStatusView(None, running, failed))
        body = client.get("/api/progress/reports/latest").json()
        self.assertEqual((body["latest"], body["running"]["level"]), (None, None))
        self.assertEqual(body["failed"]["error"], "Not enough of your week could be analysed.")

    def test_refresh_status_codes(self):
        client, service = self.make_client()
        service.refresh = AsyncMock(
            return_value=SimpleNamespace(started=True, report=stored_report(status="running"))
        )
        self.assertEqual(client.post("/api/progress/reports").status_code, 202)
        service.refresh = AsyncMock(return_value=SimpleNamespace(started=False, report=stored_report()))
        response = client.post("/api/progress/reports")
        self.assertEqual((response.status_code, response.json()["started"]), (200, False))
        service.refresh = AsyncMock(side_effect=ReportAlreadyRunning(uuid4()))
        self.assertEqual(client.post("/api/progress/reports").status_code, 409)
        service.refresh = AsyncMock(
            side_effect=ProgressStorageError("Your progress report is unavailable right now.")
        )
        response = client.post("/api/progress/reports")
        self.assertEqual(
            (response.status_code, response.json()["detail"]),
            (503, "Your progress report is unavailable right now."),
        )

    def test_history_is_bounded(self):
        client, service = self.make_client()
        service.history = AsyncMock(return_value=[stored_report(), stored_report(cefr=4.1, display_cefr=4.1)])
        response = client.get("/api/progress/reports?limit=2")
        self.assertEqual([item["level"]["code"] for item in response.json()], ["B2", "B2"])
        service.history.assert_awaited_once_with(2)
        self.assertEqual(client.get("/api/progress/reports?limit=500").status_code, 422)

    def test_legacy_content_and_new_priority_contract_are_both_preserved(self):
        client, service = self.make_client()
        legacy = stored_report(
            format_version=1,
            summary="Original assessment.",
            strengths=[{"title": "Precise words", "example": "edge cases"}],
            next_steps=["Original practice advice."],
        )
        segment = AnalysedSegment(200, SegmentAnalysis.model_validate(analysis()).verified(LEARNER), SESSION)
        coaching = ReportDraft.model_validate(report_text()).resolve(
            coaching_evidence([segment], previous_keys=set())
        )
        current = stored_report(priorities=[item.model_dump(mode="json") for item in coaching.priorities])
        service.history = AsyncMock(return_value=[current, legacy])
        body = client.get("/api/progress/reports").json()
        self.assertEqual(body[0]["priorities"][0]["evidence"]["examples"][0]["quote"], "a engineer")
        self.assertEqual(body[0]["priorities"][0]["target"]["successes"], 8)
        self.assertEqual(
            (body[1]["format_version"], body[1]["summary"], body[1]["next_steps"]),
            (1, "Original assessment.", ["Original practice advice."]),
        )


@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "Opt-in local PostgreSQL checks")
class PostgresProgressTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.connection = await engine.connect()
        self.transaction = await self.connection.begin()
        self.factory = async_sessionmaker(
            bind=self.connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        self.store = ProgressRepository(self.factory)
        self.sessions = SessionRepository(self.factory)

    async def asyncTearDown(self):
        try:
            await self.transaction.rollback()
        finally:
            await self.connection.close()
            await engine.dispose()

    async def test_reports_start_once_finish_and_list(self):
        # Clear any real running report inside the rolled-back transaction.
        await self.store.fail_running("test")
        start = {
            "period_start": NOW - timedelta(days=7),
            "period_end": NOW,
            "model": "m",
            "prompt_version": "v",
            "format_version": REPORT_FORMAT_VERSION,
        }
        report_id = await self.store.start(**start)
        with self.assertRaises(ReportAlreadyRunning) as raised:
            await self.store.start(**start)
        self.assertEqual(raised.exception.report_id, report_id)
        await self.store.finish(
            report_id,
            {
                "status": "completed",
                "cefr": 4.35,
                "display_cefr": 4.35,
                "skills": [{"key": "grammar", "score": 60}],
                "learner_words": 900,
                "priorities": [
                    ReportDraft.model_validate(report_text())
                    .resolve(
                        coaching_evidence(
                            [
                                AnalysedSegment(
                                    200, SegmentAnalysis.model_validate(analysis()).verified(LEARNER), SESSION
                                )
                            ],
                            previous_keys=set(),
                        )
                    )
                    .priorities[0]
                    .model_dump(mode="json")
                ],
            },
        )
        record = await self.store.get(report_id)
        self.assertEqual(
            (record["status"], record["cefr"], record["learner_words"]), ("completed", 4.35, 900)
        )
        self.assertIsNotNone(record["completed_at"])
        self.assertEqual(record["format_version"], REPORT_FORMAT_VERSION)
        self.assertEqual(record["priorities"][0]["evidence"]["examples"][0]["quote"], "a engineer")
        self.assertEqual((await self.store.latest_finished())["id"], report_id)
        self.assertIn(report_id, [item["id"] for item in await self.store.history(5)])
        self.assertIsNone(await self.store.running())
        self.assertEqual((await self.store.latest_attempt())["id"], report_id)
        with self.assertRaises(IntegrityError):
            async with self.factory.begin() as session:
                session.add(
                    ProgressReport(
                        status="unknown", period_start=NOW, period_end=NOW, model="m", prompt_version="v"
                    )
                )

    async def test_window_messages_and_segment_cache(self):
        conversation_id = uuid4()
        await self.sessions.append_message(conversation_id, "user", "Hello there")
        await self.sessions.append_message(conversation_id, "assistant", "Hi!")
        now = datetime.now(UTC)
        messages = [
            item
            for item in await self.store.window_messages(
                now - timedelta(minutes=5), now + timedelta(minutes=1)
            )
            if item.session_id == conversation_id
        ]
        self.assertEqual(
            [(item.sequence_number, item.role) for item in messages], [(1, "user"), (2, "assistant")]
        )
        key = SegmentKey(conversation_id, 1, 2)
        for _ in range(2):  # saving twice keeps one row
            await self.store.save_segment(
                key, prompt_version="v", model="m", learner_words=2, analysis={"a": 1}
            )
        self.assertEqual(
            await self.store.cached_segments([key], prompt_version="v", model="m"), {key: {"a": 1}}
        )
        self.assertEqual(await self.store.cached_segments([key], prompt_version="other", model="m"), {})
        await self.store.prune_segments(now + timedelta(minutes=5))
        self.assertEqual(await self.store.cached_segments([key], prompt_version="v", model="m"), {})
