"""Conversation titles: output cleaning, regeneration and the one-time automatic title."""

import asyncio
import unittest
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from app.contracts.llm import LlmClient, LlmJsonError
from app.contracts.persistence import PersistenceError
from app.domain.sessions import SessionTitle, clean_summary, clean_title
from app.lib.tasks import TaskSupervisor
from app.repositories.sessions import SessionRepository
from app.services.session_titles import (
    AutoTitler,
    NothingToTitle,
    SessionTitleService,
    SessionTitleWriter,
    TitleError,
)
from app.services.transcript import format_transcript

TRANSCRIPT = [
    {"role": "user", "content": "I want to  practise a job interview."},
    {"role": "assistant", "content": "Sure! Tell me about yourself."},
]


def llm_returning(raw):
    llm = Mock(spec=LlmClient)
    llm.complete_json = AsyncMock(return_value=raw)
    return llm


class TitleRulesTests(unittest.TestCase):
    def test_titles_are_one_clean_line(self):
        self.assertEqual(clean_title('  "Job\n Interview Practice." '), "Job Interview Practice")
        self.assertIsNone(clean_title(" ' . ' "))
        self.assertIsNone(clean_title(None))
        long = clean_title("word " * 40)
        self.assertLessEqual(len(long), 80)
        self.assertTrue(long.endswith("…"))
        self.assertIsNone(clean_summary("   "))

    def test_transcript_labels_speakers(self):
        self.assertEqual(
            format_transcript(TRANSCRIPT),
            "learner: I want to practise a job interview.\ntutor: Sure! Tell me about yourself.",
        )


class WriterTests(unittest.IsolatedAsyncioTestCase):
    async def test_writes_a_cleaned_title_and_summary(self):
        writer = SessionTitleWriter(
            llm_returning({"title": "Job Interview.", "summary": " Practised answers. "})
        )
        self.assertEqual(
            await writer.write(TRANSCRIPT), SessionTitle(title="Job Interview", summary="Practised answers.")
        )

    async def test_needs_learner_messages_and_a_usable_answer(self):
        llm = llm_returning({"title": "x", "summary": ""})
        with self.assertRaises(NothingToTitle):
            await SessionTitleWriter(llm).write([{"role": "assistant", "content": "Hi!"}])
        llm.complete_json.assert_not_awaited()
        with self.assertRaises(TitleError):
            await SessionTitleWriter(llm_returning({"title": "  ", "summary": "s"})).write(TRANSCRIPT)
        failing = Mock(spec=LlmClient)
        failing.complete_json = AsyncMock(side_effect=LlmJsonError("timeout"))
        with self.assertRaises(TitleError):
            await SessionTitleWriter(failing).write(TRANSCRIPT)

    async def test_regenerate_replaces_the_title(self):
        repository = Mock(spec=SessionRepository)
        repository.title_transcript.return_value = TRANSCRIPT
        repository.save_title.return_value = {"title": "Job Interview"}
        writer = SessionTitleWriter(llm_returning({"title": "Job Interview", "summary": "s"}))
        session_id = uuid4()
        record = await SessionTitleService(repository, writer, messages=7).regenerate(session_id)
        self.assertEqual(record, {"title": "Job Interview"})
        repository.title_transcript.assert_awaited_once_with(session_id, limit=7)
        repository.save_title.assert_awaited_once_with(
            session_id, SessionTitle("Job Interview", "s"), replace=True
        )


class AutoTitlerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tasks = TaskSupervisor()
        self.persistence = Mock(spec=SessionRepository)
        self.persistence.title_transcript.return_value = TRANSCRIPT
        self.record = {"id": uuid4(), "title": "Job Interview", "summary": "s"}
        self.persistence.save_title.return_value = self.record
        self.llm = llm_returning({"title": "Job Interview", "summary": "s"})
        self.send = AsyncMock()
        self.titler = AutoTitler(
            tasks=self.tasks,
            persistence=self.persistence,
            writer=SessionTitleWriter(self.llm),
            send=self.send,
            after=2,
        )

    async def asyncTearDown(self):
        await self.tasks.close()

    async def settle(self):
        if self.titler.task is not None:
            await asyncio.wait({self.titler.task})

    async def test_names_once_after_enough_learner_messages(self):
        session_id = uuid4()
        self.titler.restore(session_id, titled=False, learner_messages=0)
        self.titler.on_learner_message()
        self.assertIsNone(self.titler.task)
        self.titler.on_learner_message()
        await self.settle()
        self.persistence.save_title.assert_awaited_once_with(
            session_id, SessionTitle("Job Interview", "s"), replace=False
        )
        self.send.assert_awaited_once_with(self.record)
        for _ in range(3):
            self.titler.on_learner_message()
        await self.settle()
        self.assertEqual(self.llm.complete_json.await_count, 1)

    async def test_titled_sessions_are_never_renamed(self):
        self.titler.restore(uuid4(), titled=True, learner_messages=5)
        self.titler.on_learner_message()
        self.assertIsNone(self.titler.task)

    async def test_resumed_untitled_session_is_named_and_learner_title_wins(self):
        self.persistence.save_title.return_value = None
        self.titler.restore(uuid4(), titled=False, learner_messages=4)
        await self.settle()
        self.send.assert_not_awaited()
        self.titler.on_learner_message()
        await self.settle()
        self.assertEqual(self.llm.complete_json.await_count, 1)

    async def test_failure_retries_on_the_next_learner_message(self):
        self.persistence.title_transcript.side_effect = [PersistenceError("down"), TRANSCRIPT]
        self.titler.restore(uuid4(), titled=False, learner_messages=2)
        await self.settle()
        self.send.assert_not_awaited()
        self.titler.on_learner_message()
        await self.settle()
        self.send.assert_awaited_once_with(self.record)


if __name__ == "__main__":
    unittest.main()
