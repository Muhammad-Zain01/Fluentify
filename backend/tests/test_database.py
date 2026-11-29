"""Database session cleanup, health reporting, and engine lifecycle checks."""

import unittest
from unittest.mock import AsyncMock, Mock, patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.domain.ai_settings import AiPreferences
from app.lib.database import get_db
from app.main import create_app


class DatabaseSessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_session_context_closes_after_dependency_error(self):
        session = Mock()
        manager = AsyncMock()
        manager.__aenter__.return_value = session
        with patch("app.lib.database.session_factory", return_value=manager):
            dependency = get_db()
            self.assertIs(await anext(dependency), session)
            with self.assertRaisesRegex(RuntimeError, "request failed"):
                await dependency.athrow(RuntimeError("request failed"))
        manager.__aexit__.assert_awaited_once()

    async def test_engine_disposed_even_when_voice_startup_fails(self):
        runtime = Mock()
        runtime.start = AsyncMock(side_effect=RuntimeError("startup failed"))
        runtime.close = AsyncMock()
        engine = Mock()
        engine.dispose = AsyncMock()
        with (
            patch("app.bootstrap.VoiceProviderRuntime", return_value=runtime),
            patch(
                "app.bootstrap.AiSettingsRepository.load",
                new_callable=AsyncMock,
                return_value=AiPreferences(),
            ),
            patch("app.bootstrap.app_logger.configure"),
            patch("app.bootstrap.engine", engine),
        ):
            app = create_app()
            with self.assertRaisesRegex(RuntimeError, "startup failed"):
                async with app.router.lifespan_context(app):
                    self.fail("Failed startup must not yield.")
        runtime.close.assert_awaited_once()
        engine.dispose.assert_awaited_once()


class DatabaseHealthTests(unittest.TestCase):
    def test_health_checks_database_and_reports_failure_without_details(self):
        for failure in (None, SQLAlchemyError("private connection details")):
            with self.subTest(unavailable=failure is not None):
                session = Mock()
                session.execute = AsyncMock(side_effect=failure)

                async def override():
                    yield session

                app = create_app()
                app.dependency_overrides[get_db] = override
                # No lifespan: this unit test does not start speech providers.
                response = TestClient(app).get("/health")
                session.execute.assert_awaited_once()
                self.assertEqual(str(session.execute.call_args.args[0]), "SELECT 1")
                self.assertEqual(response.status_code, 503 if failure else 200)
                self.assertEqual(
                    response.json(), {"detail": "Database unavailable."} if failure else {"status": "ok"}
                )
