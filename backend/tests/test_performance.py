"""Session performance evaluation: prompts, evaluator, tracker and wiring."""

import asyncio
import tempfile
import unittest
from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from support.providers import voice_providers

from app.contracts.llm import LlmClient, LlmJsonError
from app.controllers.voice_session import VoiceSession
from app.domain.performance import (
    CATEGORIES,
    PerformanceSnapshot,
    Scores,
    SessionPerformance,
    WindowMessage,
    evaluator_json_schema,
)
from app.lib.prompts import PromptLoader
from app.lib.tasks import TaskSupervisor
from app.repositories.sessions import SessionRepository
from app.services.performance_evaluator import (
    Evaluation,
    EvaluationError,
    PerformanceEvaluator,
    build_request,
    system_prompt,
)
from app.services.performance_tracker import PerformanceTracker
from app.services.voice.registry import SessionRegistry
from app.services.voice.turn import VoiceTurnService

WINDOW = [
    WindowMessage("user", "I work as a nurse in Leeds and I go there yesterday.", 1, assessed=False),
    WindowMessage("assistant", "What did you do yesterday?", 3),
    WindowMessage("user", "Yesterday I go to the office and  meet my client.", 4),
    WindowMessage("assistant", "How did the meeting go?", 5),
    WindowMessage("user", "It was good, we discuss about the deadline.", 6),
]


def model_output(**overrides):
    output = {
        "mistakes": [
            {
                "category": "grammar",
                "said": "I go to the office",
                "better": "I went to the office",
                "why": "Use past tense for finished actions.",
            },
            {
                "category": "grammar",
                "said": "We discussed about",
                "better": "We discussed",
                "why": "Discuss takes no preposition.",
            },
        ],
        "scores": {"grammar": 55, "vocabulary": None, "fluency": 61},
        "summary": "Past tense is consistently missing.",
        "memories": [],
    }
    output.update(overrides)
    return output


def snapshot(through: int, grammar: int | None = 60) -> PerformanceSnapshot:
    return PerformanceSnapshot(
        mistakes=[],
        scores=Scores(grammar=grammar),
        summary="Earlier.",
        evaluated_through=through,
        created_at=datetime.now(UTC),
    )


class FakeJsonLlm(LlmClient):
    def __init__(self, result=None, error: Exception | None = None):
        self.result = result if result is not None else model_output()
        self.error = error
        self.calls = []

    async def complete_json(self, system_prompt, messages, schema, *, schema_name, timeout=None):
        self.calls.append(
            {"system": system_prompt, "messages": messages, "schema": schema, "name": schema_name}
        )
        if self.error:
            raise self.error
        return self.result


class PromptTests(unittest.TestCase):
    def test_tutor_and_evaluator_prompts_are_separate_files(self):
        tutor = PromptLoader("tutor").load()
        evaluator = PromptLoader("evaluator").load()
        self.assertIn("Mira", tutor)
        self.assertIn("strict, impartial English examiner", evaluator)
        self.assertNotIn("Mira", evaluator)

    def test_missing_and_empty_prompts_name_the_file(self):
        with tempfile.TemporaryDirectory() as folder:
            missing = PromptLoader(path=Path(folder) / "evaluator.md")
            with self.assertRaisesRegex(RuntimeError, "backend/prompts/evaluator.md"):
                missing.load()
            empty = Path(folder) / "evaluator.md"
            empty.write_text("  \n", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "is empty"):
                PromptLoader(path=empty).load()


class SchemaTests(unittest.TestCase):
    def test_strict_schema_requires_every_field_and_forbids_extras(self):
        schema = evaluator_json_schema()
        self.assertEqual(schema["required"], ["mistakes", "scores", "summary", "memories"])
        self.assertFalse(schema["additionalProperties"])
        mistake = schema["properties"]["mistakes"]["items"]
        self.assertFalse(mistake["additionalProperties"])
        self.assertEqual(mistake["required"], ["category", "said", "better", "why"])
        scores = schema["properties"]["scores"]
        self.assertEqual(scores["required"], list(CATEGORIES))
        self.assertEqual(scores["properties"]["grammar"]["type"], ["integer", "null"])
        memory = schema["properties"]["memories"]["items"]
        self.assertFalse(memory["additionalProperties"])
        self.assertEqual(memory["required"], ["memory_key", "label", "value", "evidence", "event_date"])

    def test_performance_round_trips_through_json(self):
        performance = SessionPerformance(current=snapshot(8), previous=snapshot(4, grammar=None))
        restored = SessionPerformance.model_validate(performance.to_json())
        self.assertEqual(restored, performance)
        self.assertIsNone(performance.to_json()["previous"]["scores"]["grammar"])
        self.assertNotIn("memories", performance.to_json()["current"])


def memory(key="work.profession", value="Nurse", evidence="I work as a nurse", **extra):
    return {
        "memory_key": key,
        "label": "Profession",
        "value": value,
        "evidence": evidence,
        "event_date": None,
    } | extra


class EvaluatorTests(unittest.IsolatedAsyncioTestCase):
    async def test_request_separates_context_from_new_messages(self):
        llm = FakeJsonLlm()
        await PerformanceEvaluator(llm).evaluate(WINDOW, snapshot(2))
        call = llm.calls[0]
        content = call["messages"][0]["content"]
        context, new = content.split("New conversation to assess:")
        self.assertIn("learner: I work as a nurse in Leeds", context)
        self.assertIn("tutor: What did you do yesterday?", new)
        self.assertIn("learner: Yesterday I go to the office and meet my client.", new)
        self.assertIn('"grammar": 60', content)
        self.assertEqual(call["system"], system_prompt(PromptLoader("evaluator").load()))
        self.assertEqual(call["schema"], evaluator_json_schema())
        request = build_request(WINDOW, None, today=date(2026, 10, 15))
        self.assertIn("Previous assessment: none", request)
        self.assertIn("Today's date: 2026-10-15", request)
        self.assertIn(
            "Earlier conversation (context only, already assessed):\nnone", build_request(WINDOW[1:], None)
        )

    def test_system_prompt_lists_memory_areas_from_the_domain(self):
        prompt = system_prompt(PromptLoader("evaluator").load())
        self.assertIn("`work.<slug>`", prompt)
        self.assertIn("`work.profession`", prompt)
        self.assertNotIn("{{MEMORY_AREAS}}", prompt)
        with self.assertRaisesRegex(RuntimeError, "MEMORY_AREAS"):
            system_prompt("No placeholder here.")

    async def test_snapshot_keeps_null_scores_and_batch_position(self):
        result = await PerformanceEvaluator(FakeJsonLlm()).evaluate(WINDOW, None)
        self.assertIsInstance(result, Evaluation)
        self.assertEqual(result.snapshot.scores.grammar, 55)
        self.assertIsNone(result.snapshot.scores.vocabulary)
        self.assertEqual(result.snapshot.evaluated_through, 6)
        self.assertIsNotNone(result.snapshot.created_at.tzinfo)
        self.assertEqual(result.memories, [])

    async def test_mistakes_must_quote_a_new_learner_message(self):
        output = model_output(
            mistakes=[
                {"category": "grammar", "said": "i GO to the office", "better": "I went", "why": "Tense."},
                {
                    "category": "grammar",
                    "said": "we discuss about the deadline",
                    "better": "we discussed the deadline",
                    "why": "No preposition.",
                },
                {
                    "category": "vocabulary",
                    "said": "How did the meeting go",
                    "better": "-",
                    "why": "Tutor text.",
                },
                {
                    "category": "grammar",
                    "said": "I go there yesterday",
                    "better": "-",
                    "why": "Context line.",
                },
                {"category": "fluency", "said": "I never said this", "better": "-", "why": "Invented."},
            ]
        )
        result = await PerformanceEvaluator(FakeJsonLlm(output)).evaluate(WINDOW, None)
        self.assertEqual(
            [item.said for item in result.snapshot.mistakes],
            ["i GO to the office", "we discuss about the deadline"],
        )

    async def test_memories_must_be_valid_and_stated_in_a_new_learner_message(self):
        batch = [*WINDOW, WindowMessage("user", "I work as a teacher now. I love football!", 8)]
        output = model_output(
            memories=[
                memory(value="Nurse", evidence="I work as a nurse"),  # context line only
                memory(value="Teacher", evidence="I work as a teacher now"),
                memory(key="interest.football", value="Football", evidence="i love FOOTBALL"),
                memory(key="hobby.football", evidence="I love football"),  # unknown area
                memory(key="interest.chess", value="Chess", evidence="I love chess"),  # never said
                {"memory_key": "work.employer"},  # incomplete
                memory(key=" Work.Profession ", value="Head teacher", evidence="I work as a teacher"),
            ]
        )
        result = await PerformanceEvaluator(FakeJsonLlm(output)).evaluate(batch, None)
        saved = {item.memory_key: item for item in result.memories}
        self.assertEqual(list(saved), ["work.profession", "interest.football"])
        self.assertEqual(saved["work.profession"].value, "Head teacher")
        self.assertEqual(
            (saved["interest.football"].kind, saved["interest.football"].category), ("fact", "interests")
        )

    async def test_event_dates_are_parsed(self):
        batch = [WindowMessage("user", "My interview is on Friday the 23rd.", 2)]
        event = memory(
            key="event.job_interview",
            value="Job interview",
            evidence="My interview is on Friday",
            event_date="2026-10-23",
        )
        result = await PerformanceEvaluator(FakeJsonLlm(model_output(memories=[event]))).evaluate(batch, None)
        self.assertEqual(result.memories[0].event_date, date(2026, 10, 23))
        self.assertEqual(result.memories[0].kind, "event")

    async def test_invalid_output_raises_evaluation_error(self):
        for bad in (
            model_output(scores={"grammar": 140, "vocabulary": 50, "fluency": 50}),
            model_output(summary=None),
            model_output(memories=None),
            {"unexpected": True},
        ):
            with self.subTest(bad=bad), self.assertRaises(EvaluationError):
                await PerformanceEvaluator(FakeJsonLlm(bad)).evaluate(WINDOW, None)

    async def test_batch_without_new_learner_messages_is_rejected_before_calling_the_model(self):
        llm = FakeJsonLlm()
        for batch in (
            [WindowMessage("assistant", "Hello", 1)],
            [WindowMessage("user", "Old message", 1, assessed=False), WindowMessage("assistant", "Hi", 2)],
        ):
            with self.subTest(batch=batch), self.assertRaises(EvaluationError):
                await PerformanceEvaluator(llm).evaluate(batch, None)
        self.assertEqual(llm.calls, [])


class TrackerTests(unittest.IsolatedAsyncioTestCase):
    def make(self, *, saved=True, open_=True, evaluate=None, pending=(0,), on_saved=None):
        self.persistence = Mock(spec=SessionRepository)
        self.persistence.evaluation_batch.return_value = WINDOW
        # Learner messages still waiting after each saved batch, in call order.
        self.persistence.performance_state.side_effect = [(None, count) for count in pending] + [
            (None, 0)
        ] * 10
        self.persistence.save_performance.side_effect = (
            (lambda _id, value, memories: SessionPerformance(current=value))
            if saved
            else (lambda _id, value, memories: None)
        )
        self.evaluator = Mock(spec=PerformanceEvaluator)
        self.evaluator.evaluate = evaluate or AsyncMock(return_value=Evaluation(snapshot(6)))
        self.send = AsyncMock()
        self.send_failed = AsyncMock()
        tracker = PerformanceTracker(
            tasks=TaskSupervisor(),
            persistence=self.persistence,
            evaluator=self.evaluator,
            send=self.send,
            send_failed=self.send_failed,
            is_open=lambda: open_,
            on_saved=on_saved,
            every=5,
            window=10,
        )
        tracker.restore(uuid4(), 0)
        return tracker

    async def finish(self, tracker):
        if tracker.task is not None:
            await tracker.task

    async def test_evaluates_the_batch_after_the_checkpoint_on_every_fifth_learner_message(self):
        tracker = self.make()
        for _ in range(4):
            tracker.on_learner_message()
        self.assertIsNone(tracker.task)
        tracker.on_learner_message()
        await self.finish(tracker)
        self.persistence.evaluation_batch.assert_awaited_once()
        self.assertEqual(
            self.persistence.evaluation_batch.await_args.kwargs,
            {"after": 0, "learner_limit": 5, "window": 10},
        )
        self.send.assert_awaited_once()
        self.assertIn("current", self.send.await_args.args[0])
        for _ in range(5):
            tracker.on_learner_message()
        await self.finish(tracker)
        self.assertEqual(self.evaluator.evaluate.await_count, 2)

    async def test_a_lesson_keeps_scores_but_saves_no_personal_memories(self):
        tracker = self.make(evaluate=AsyncMock(return_value=Evaluation(snapshot(6), [Mock()])))
        tracker.collect_memories = False
        for _ in range(5):
            tracker.on_learner_message()
        await self.finish(tracker)
        self.assertEqual(self.persistence.save_performance.await_args.args[2], [])
        self.send.assert_awaited_once()

    async def test_memories_are_saved_with_the_snapshot_and_refresh_the_tutor_context(self):
        drafts = [Mock()]
        on_saved = Mock()
        tracker = self.make(
            evaluate=AsyncMock(return_value=Evaluation(snapshot(6), drafts)), on_saved=on_saved
        )
        for _ in range(5):
            tracker.on_learner_message()
        await self.finish(tracker)
        self.assertIs(self.persistence.save_performance.await_args.args[2], drafts)
        on_saved.assert_called_once_with()

    async def test_restore_resumes_the_cadence_and_starts_a_waiting_batch(self):
        tracker = self.make()
        tracker.restore(uuid4(), 3)
        tracker.on_learner_message()
        self.assertIsNone(tracker.task)
        tracker.on_learner_message()
        await self.finish(tracker)
        self.evaluator.evaluate.assert_awaited_once()
        tracker = self.make()
        tracker.restore(uuid4(), 7)
        self.assertIsNotNone(tracker.task)
        await self.finish(tracker)
        self.evaluator.evaluate.assert_awaited_once()

    async def test_previous_snapshot_sets_the_checkpoint_and_context(self):
        tracker = self.make()
        stored = SessionPerformance(current=snapshot(2))
        self.persistence.performance_state.side_effect = [(stored, 5), (stored, 0)]
        for _ in range(5):
            tracker.on_learner_message()
        await self.finish(tracker)
        self.assertEqual(self.evaluator.evaluate.await_args.args[1], stored.current)
        self.assertEqual(self.persistence.evaluation_batch.await_args.kwargs["after"], 2)

    async def test_catches_up_on_every_full_batch_waiting(self):
        # Storage is read before each batch: 12 waiting, then 7, then 5, then 2.
        tracker = self.make(pending=(12, 7, 5, 2))
        for _ in range(5):
            tracker.on_learner_message()
        await self.finish(tracker)
        self.assertEqual(self.evaluator.evaluate.await_count, 3)
        self.assertEqual(self.send.await_count, 3)
        # The 2 still waiting count toward the next trigger.
        for _ in range(2):
            tracker.on_learner_message()
        self.assertFalse(tracker.running)
        tracker.on_learner_message()
        self.assertTrue(tracker.running)
        await self.finish(tracker)

    async def test_new_messages_never_cancel_a_running_batch(self):
        release = asyncio.Event()

        async def slow(batch, previous):
            await release.wait()
            return Evaluation(snapshot(6))

        tracker = self.make(evaluate=AsyncMock(side_effect=slow), pending=(5, 5, 0))
        for _ in range(5):
            tracker.on_learner_message()
        first = tracker.task
        for _ in range(5):
            tracker.on_learner_message()
        self.assertIs(tracker.task, first)
        release.set()
        await self.finish(tracker)
        self.assertFalse(first.cancelled())
        self.assertEqual(self.evaluator.evaluate.await_count, 2)

    async def test_empty_batch_does_nothing(self):
        tracker = self.make()
        self.persistence.evaluation_batch.return_value = []
        for _ in range(5):
            tracker.on_learner_message()
        await self.finish(tracker)
        self.evaluator.evaluate.assert_not_awaited()
        self.send_failed.assert_not_awaited()

    async def test_failures_notify_the_client_and_retry_on_the_next_message(self):
        for error in (LlmJsonError("timeout"), EvaluationError("bad"), RuntimeError("unexpected")):
            with self.subTest(error=type(error).__name__):
                tracker = self.make(evaluate=AsyncMock(side_effect=error))
                for _ in range(5):
                    tracker.on_learner_message()
                await self.finish(tracker)
                self.persistence.save_performance.assert_not_called()
                self.send.assert_not_awaited()
                self.send_failed.assert_awaited_once()
                tracker.on_learner_message()
                await self.finish(tracker)
                self.assertEqual(self.evaluator.evaluate.await_count, 2)
        tracker = self.make(saved=False)
        for _ in range(5):
            tracker.on_learner_message()
        await self.finish(tracker)
        self.persistence.save_performance.assert_awaited_once()
        self.send.assert_not_awaited()
        self.send_failed.assert_not_awaited()

    async def test_failure_on_a_closed_socket_sends_nothing(self):
        tracker = self.make(open_=False, evaluate=AsyncMock(side_effect=EvaluationError("bad")))
        for _ in range(5):
            tracker.on_learner_message()
        await self.finish(tracker)
        self.send_failed.assert_not_awaited()

    async def test_closed_socket_still_saves_but_does_not_send(self):
        tracker = self.make(open_=False)
        for _ in range(5):
            tracker.on_learner_message()
        await self.finish(tracker)
        self.persistence.save_performance.assert_awaited_once()
        self.send.assert_not_awaited()

    async def test_cancel_stops_a_running_evaluation(self):
        started = asyncio.Event()

        async def slow(batch, previous):
            started.set()
            await asyncio.sleep(10)

        tracker = self.make(evaluate=AsyncMock(side_effect=slow))
        for _ in range(5):
            tracker.on_learner_message()
        task = tracker.task
        await started.wait()
        tracker.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertIsNone(tracker.task)

    async def test_unbound_tracker_ignores_messages(self):
        tracker = PerformanceTracker(
            tasks=TaskSupervisor(),
            persistence=Mock(),
            evaluator=Mock(),
            send=AsyncMock(),
            send_failed=AsyncMock(),
            is_open=lambda: True,
            every=1,
        )
        tracker.on_learner_message()
        self.assertIsNone(tracker.task)


class VoiceSessionPerformanceTests(unittest.IsolatedAsyncioTestCase):
    async def test_ready_event_carries_stored_performance_and_text_notifies_tracker(self):
        stored = SessionPerformance(current=snapshot(4))
        persistence = Mock(spec=SessionRepository)
        persistence.start.return_value = []
        persistence.duration.return_value = 0
        persistence.performance_state.return_value = (stored, 2)
        persistence.title_state.return_value = (True, 0)
        writer = Mock()
        writer.send_control = AsyncMock()
        writer.drain = AsyncMock()
        session = VoiceSession(
            session_id=str(uuid4()),
            writer=writer,
            deps=voice_providers(create_llm=Mock),
            close_socket=AsyncMock(),
            registry=SessionRegistry(),
            persistence=persistence,
            vocabulary=None,
            memory=None,
        )
        session._turns = Mock(spec=VoiceTurnService)
        session._turns.ensure_tts = AsyncMock(return_value=Mock(sample_rate=24000))
        session._turns.cancel = AsyncMock()
        session._turns.drop_tts = AsyncMock()
        session._turns.start = AsyncMock()
        self.addAsyncCleanup(session.on_disconnect)

        await session.handle_event({"type": "session.start", "protocol_version": 1})
        ready = writer.send_control.await_args_list[-1].args[0]
        self.assertEqual(ready["type"], "session.ready")
        self.assertEqual(ready["performance"], stored.to_json())
        self.assertEqual(ready["performance_cadence"], {"every": 5, "window": 10})

        session._performance.on_learner_message = Mock()
        await session.handle_event({"type": "user.text", "text": "Hello"})
        session._performance.on_learner_message.assert_called_once_with()

    async def test_result_after_reconnect_reaches_the_new_socket(self):
        registry = SessionRegistry()
        database_id = str(uuid4())

        def socket():
            writer = Mock()
            writer.send_control = AsyncMock()
            session = VoiceSession(
                session_id=str(uuid4()),
                writer=writer,
                deps=voice_providers(create_llm=Mock),
                close_socket=AsyncMock(),
                registry=registry,
                persistence=Mock(spec=SessionRepository),
                vocabulary=None,
                memory=None,
            )
            session._database_session_id = database_id
            session.started = True
            registry.register(session)
            return session, writer

        old, old_writer = socket()
        new, new_writer = socket()
        old.closed = True
        registry.drop_session(old)

        await old._send_performance({"current": None})
        await old._send_performance_failed()
        self.assertEqual(
            [call.args[0]["type"] for call in new_writer.send_control.await_args_list],
            ["performance.updated", "performance.failed"],
        )
        self.assertTrue(
            all(
                call.args[0]["session_id"] == new.session_id
                for call in new_writer.send_control.await_args_list
            )
        )
        old_writer.send_control.assert_not_awaited()

        new.closed = True
        self.assertIsNone(old._performance_target())
