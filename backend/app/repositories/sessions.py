"""Short transactions for the existing voice conversation lifecycle."""

from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from asyncpg import PostgresError
from pydantic import ValidationError
from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contracts.conversation import HistoryMessage, SessionRecord
from app.contracts.persistence import DurationError, PersistenceError, SessionNotFound
from app.domain.learning_ui import validate_parts
from app.domain.memory import PersonalMemoryDraft
from app.domain.mistakes import observations_from_parts
from app.domain.performance import PerformanceSnapshot, Scores, SessionPerformance, WindowMessage
from app.domain.sessions import InvalidDuration, SessionTitle, validate_duration
from app.lib.logger import app_logger
from app.models import LessonAttempt, Message, Session
from app.repositories.memory import record_mistakes, save_personal_memories


def _validated_duration(value: object) -> int:
    try:
        return validate_duration(value)
    except InvalidDuration as error:
        raise DurationError(str(error)) from error


class SessionRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    @asynccontextmanager
    async def _transaction(self, session_id: UUID, operation: str) -> AsyncIterator[AsyncSession]:
        try:
            async with self._session_factory.begin() as session:
                yield session
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError) as error:
            app_logger.error(
                "database.persistence.failed",
                exception=error,
                session_id=str(session_id),
                operation=operation,
            )
            raise PersistenceError("The conversation could not be saved. Please try again.") from None

    async def _ensure_session(self, session: AsyncSession, session_id: UUID) -> None:
        await session.execute(
            insert(Session).values(id=session_id).on_conflict_do_nothing(index_elements=[Session.id])
        )

    async def create_session(self, title: str | None = None) -> SessionRecord:
        """Create a durable session before the client opens its voice socket."""
        session_id = uuid4()
        try:
            async with self._session_factory.begin() as session:
                conversation = Session(id=session_id, title=title)
                session.add(conversation)
                await session.flush()
                await session.refresh(conversation)
                return self._session_record(conversation, message_count=0)
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError) as error:
            app_logger.error(
                "database.persistence.failed",
                exception=error,
                session_id=str(session_id),
                operation="create_session",
            )
            raise PersistenceError("The conversation could not be created. Please try again.") from None

    async def list_sessions(self, limit: int = 50) -> list[SessionRecord]:
        """Return recent sessions and message counts for the session picker."""
        statement = _record_select().order_by(Session.created_at.desc()).limit(limit)
        try:
            async with self._session_factory() as session:
                rows = (await session.execute(statement)).mappings().all()
                return [_record(row) for row in rows]
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError) as error:
            app_logger.error("database.persistence.failed", exception=error, operation="list_sessions")
            raise PersistenceError("The conversations could not be loaded. Please try again.") from None

    async def get_session(self, session_id: UUID) -> SessionRecord:
        async with self._transaction(session_id, "get_session") as session:
            return await _load_record(session, session_id)

    async def rename(self, session_id: UUID, title: str) -> SessionRecord:
        """A learner's own title; the summary is kept because it still describes the conversation."""
        async with self._transaction(session_id, "rename") as session:
            renamed = await session.scalar(
                update(Session).where(Session.id == session_id).values(title=title).returning(Session.id)
            )
            if renamed is None:
                raise SessionNotFound("This conversation no longer exists.")
            return await _load_record(session, session_id)

    async def delete_session(self, session_id: UUID) -> None:
        """Delete a conversation; its messages and cached progress analyses cascade.

        Learner memory and vocabulary never reference sessions, so they are kept.
        """
        async with self._transaction(session_id, "delete_session") as session:
            deleted = await session.scalar(
                delete(Session).where(Session.id == session_id).returning(Session.id)
            )
            if deleted is None:
                raise SessionNotFound("This conversation no longer exists.")

    async def title_state(self, session_id: UUID) -> tuple[bool, int]:
        """Whether the session has a title, and how many learner messages it has."""
        async with self._transaction(session_id, "title_state") as session:
            title = await session.scalar(select(Session.title).where(Session.id == session_id))
            learner = await session.scalar(
                select(func.count(Message.id)).where(Message.session_id == session_id, Message.role == "user")
            )
            return title is not None, learner or 0

    async def title_transcript(self, session_id: UUID, *, limit: int) -> list[HistoryMessage]:
        """The latest `limit` messages, oldest first, for naming the conversation."""
        async with self._transaction(session_id, "title_transcript") as session:
            if await session.get(Session, session_id) is None:
                raise SessionNotFound("This conversation no longer exists.")
            messages = (
                await session.scalars(
                    select(Message)
                    .where(Message.session_id == session_id)
                    .order_by(Message.sequence_number.desc())
                    .limit(limit)
                )
            ).all()
            return [{"role": message.role, "content": message.content} for message in reversed(messages)]

    async def save_title(
        self, session_id: UUID, generated: SessionTitle, *, replace: bool
    ) -> SessionRecord | None:
        """Store a generated title and summary.

        Without `replace` it only fills an untitled session, so an automatic title
        never overwrites one the learner typed or regenerated meanwhile; None then.
        """
        condition = Session.id == session_id
        if not replace:
            condition = condition & Session.title.is_(None)
        async with self._transaction(session_id, "save_title") as session:
            saved = await session.scalar(
                update(Session)
                .where(condition)
                .values(title=generated.title, summary=generated.summary)
                .returning(Session.id)
            )
            if saved is None:
                if replace:
                    raise SessionNotFound("This conversation no longer exists.")
                return None
            return await _load_record(session, session_id)

    async def vocabulary_state(self, session_id: UUID) -> dict | None:
        """The live vocabulary suggestions saved on the session, as stored."""
        async with self._transaction(session_id, "vocabulary_state") as session:
            return await session.scalar(select(Session.vocabulary).where(Session.id == session_id))

    async def save_vocabulary_state(self, session_id: UUID, state: dict) -> None:
        async with self._transaction(session_id, "save_vocabulary_state") as session:
            await session.execute(update(Session).where(Session.id == session_id).values(vocabulary=state))

    @staticmethod
    def _session_record(conversation: Session, *, message_count: int) -> SessionRecord:
        return {
            "id": conversation.id,
            "title": conversation.title,
            "summary": conversation.summary,
            "status": conversation.status,
            "created_at": conversation.created_at,
            "started_at": conversation.started_at,
            "ended_at": conversation.ended_at,
            "duration_seconds": conversation.duration_seconds,
            "message_count": message_count,
            "lesson_id": None,
            "scores": None,
        }

    async def start(self, session_id: UUID, *, history_limit: int = 20) -> list[HistoryMessage]:
        """Ensure an active session and recover bounded context from PostgreSQL."""
        async with self._transaction(session_id, "start") as session:
            await self._ensure_session(session, session_id)
            conversation = await session.get(Session, session_id)
            if conversation.status != "active":
                raise PersistenceError("This conversation has already been completed. Start a new session.")
            messages = (
                await session.scalars(
                    select(Message)
                    .where(Message.session_id == session_id)
                    .order_by(Message.sequence_number.desc())
                    .limit(history_limit)
                )
            ).all()
            return [_history_message(message, session_id) for message in reversed(messages)]

    async def append_message(
        self, session_id: UUID, role: str, content: str, parts: list[dict] | None = None
    ) -> None:
        async with self._transaction(session_id, "append_message") as session:
            await self._ensure_session(session, session_id)
            # Every writer locks the parent before allocating a sequence number.
            # This serializes concurrent writes without holding a socket-long session.
            conversation = await session.scalar(
                select(Session).where(Session.id == session_id).with_for_update()
            )
            if conversation.status != "active":
                raise PersistenceError("This conversation has already been completed.")
            sequence = await session.scalar(
                select(func.coalesce(func.max(Message.sequence_number), 0) + 1).where(
                    Message.session_id == session_id
                )
            )
            session.add(
                Message(
                    session_id=session_id,
                    sequence_number=sequence,
                    role=role,
                    content=content,
                    parts=parts or None,
                )
            )
            if role == "assistant" and parts:
                await _remember_corrections(session, session_id, parts)

    async def evaluation_batch(
        self, session_id: UUID, *, after: int, learner_limit: int, window: int
    ) -> list[WindowMessage]:
        """The next unassessed learner messages with their tutor replies, oldest first.

        Earlier messages fill the rest of `window` as context (`assessed=False`),
        so every learner message is assessed exactly once, even after a failure.
        """
        async with self._transaction(session_id, "evaluation_batch") as session:
            in_session = Message.session_id == session_id
            learner = (
                await session.scalars(
                    select(Message.sequence_number)
                    .where(in_session, Message.role == "user", Message.sequence_number > after)
                    .order_by(Message.sequence_number)
                    .limit(learner_limit)
                )
            ).all()
            if not learner:
                return []
            last = learner[-1]
            batch = (
                await session.scalars(
                    select(Message)
                    .where(in_session, Message.sequence_number > after, Message.sequence_number <= last)
                    .order_by(Message.sequence_number)
                )
            ).all()
            context = (
                await session.scalars(
                    select(Message)
                    .where(in_session, Message.sequence_number <= after)
                    .order_by(Message.sequence_number.desc())
                    .limit(max(0, window - len(batch)))
                )
            ).all()
            return [_window_message(message, assessed=False) for message in reversed(context)] + [
                _window_message(message, assessed=True) for message in batch
            ]

    async def performance_state(self, session_id: UUID) -> tuple[SessionPerformance | None, int]:
        """Return stored performance and learner messages not yet evaluated."""
        async with self._transaction(session_id, "performance_state") as session:
            stored = await session.scalar(select(Session.performance).where(Session.id == session_id))
            performance = _load_performance(stored, session_id)
            evaluated_through = performance.current.evaluated_through if performance else 0
            pending = await session.scalar(
                select(func.count(Message.id)).where(
                    Message.session_id == session_id,
                    Message.role == "user",
                    Message.sequence_number > evaluated_through,
                )
            )
            return performance, pending or 0

    async def save_performance(
        self,
        session_id: UUID,
        snapshot: PerformanceSnapshot,
        memories: Sequence[PersonalMemoryDraft] = (),
    ) -> SessionPerformance | None:
        """Rotate current into previous and save the batch's personal memories atomically.

        Returns None, saving nothing, when the snapshot is stale.
        """
        async with self._transaction(session_id, "save_performance") as session:
            conversation = await session.scalar(
                select(Session).where(Session.id == session_id).with_for_update()
            )
            if conversation is None:
                return None
            stored = _load_performance(conversation.performance, session_id)
            if stored is not None and stored.current.evaluated_through >= snapshot.evaluated_through:
                return None
            performance = SessionPerformance(current=snapshot, previous=stored.current if stored else None)
            conversation.performance = performance.to_json()
            await save_personal_memories(session, memories)
            return performance

    async def duration(self, session_id: UUID) -> int:
        async with self._transaction(session_id, "duration") as session:
            value = await session.scalar(
                select(Session.duration_seconds).where(Session.id == session_id, Session.status == "active")
            )
            if value is None:
                raise DurationError("This practice session is missing or already completed.")
            return value

    async def update_duration(self, session_id: UUID, reported_total: int) -> int:
        _validated_duration(reported_total)
        async with self._transaction(session_id, "update_duration") as session:
            value = await session.scalar(
                update(Session)
                .where(Session.id == session_id, Session.status == "active")
                .values(duration_seconds=func.greatest(Session.duration_seconds, reported_total))
                .returning(Session.duration_seconds)
            )
            if value is None:
                raise DurationError("This practice session is missing or already completed.")
        # Leave the transaction context (commit) before the caller acknowledges.
        return value

    async def complete(self, session_id: UUID, duration_seconds: int) -> int:
        _validated_duration(duration_seconds)
        values = {
            "status": "completed",
            "ended_at": func.now(),
            "duration_seconds": func.greatest(Session.duration_seconds, duration_seconds),
        }
        async with self._transaction(session_id, "complete") as session:
            value = await session.scalar(
                update(Session)
                .where(Session.id == session_id, Session.status == "active")
                .values(**values)
                .returning(Session.duration_seconds)
            )
            if value is None:
                raise DurationError("This practice session is missing or already completed.")
        return value


def _record_select() -> Select:
    message_count = (
        select(func.count(Message.id))
        .where(Message.session_id == Session.id)
        .scalar_subquery()
        .label("message_count")
    )
    return select(
        Session.id,
        Session.title,
        Session.summary,
        Session.status,
        Session.created_at,
        Session.started_at,
        Session.ended_at,
        Session.duration_seconds,
        message_count,
        Session.performance["current"]["scores"].label("scores"),
        LessonAttempt.lesson_id,
    ).outerjoin(LessonAttempt, LessonAttempt.session_id == Session.id)


def _record(row: Mapping) -> SessionRecord:
    return cast(SessionRecord, {**row, "scores": _valid_scores(row["scores"])})


def _valid_scores(raw: object) -> dict[str, int | None] | None:
    """Unreadable stored scores are shown as none, never as a listing failure."""
    if not isinstance(raw, dict):
        return None
    try:
        return Scores.model_validate(raw).model_dump()
    except ValidationError:
        return None


async def _load_record(session: AsyncSession, session_id: UUID) -> SessionRecord:
    row = (await session.execute(_record_select().where(Session.id == session_id))).mappings().first()
    if row is None:
        raise SessionNotFound("This conversation no longer exists.")
    return _record(row)


async def _remember_corrections(session: AsyncSession, session_id: UUID, parts: list[dict]) -> None:
    """Count the reply's correction-card mistakes against the learner message it answered.

    In a lesson, its own target patterns are deliberate practice and are not counted.
    Runs in a savepoint: a memory failure is logged and never loses the message.
    """
    learner_text = await session.scalar(
        select(Message.content)
        .where(Message.session_id == session_id, Message.role == "user")
        .order_by(Message.sequence_number.desc())
        .limit(1)
    )
    observations = observations_from_parts(parts, learner_text) if learner_text else []
    if observations:
        practised = await session.scalar(
            select(LessonAttempt.target_patterns).where(LessonAttempt.session_id == session_id)
        )
        observations = [item for item in observations if item.pattern_key not in (practised or ())]
    if not observations:
        return
    try:
        async with session.begin_nested():
            await record_mistakes(session, observations, datetime.now(UTC))
    except (SQLAlchemyError, PostgresError) as error:
        app_logger.error("database.mistakes.failed", exception=error, session_id=str(session_id))


def _window_message(message: Message, *, assessed: bool) -> WindowMessage:
    return WindowMessage(
        role=message.role,
        content=message.content,
        sequence_number=message.sequence_number,
        assessed=assessed,
    )


def _history_message(message: Message, session_id: UUID) -> HistoryMessage:
    """Stored parts are validated again; incompatible ones fall back to plain text."""
    item: HistoryMessage = {"role": message.role, "content": message.content}
    if message.parts is not None:
        parts = validate_parts(message.parts)
        if parts is None:
            app_logger.warning("database.parts.invalid", session_id=str(session_id))
        else:
            item["parts"] = parts
    return item


def _load_performance(raw: dict | None, session_id: UUID) -> SessionPerformance | None:
    """Unreadable stored performance is treated as absent, never as a session failure."""
    if not raw:
        return None
    try:
        return SessionPerformance.model_validate(raw)
    except ValidationError:
        app_logger.warning("database.performance.invalid", session_id=str(session_id))
        return None
