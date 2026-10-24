"""Regression coverage for the session routes used by the frontend."""

import unittest
from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient

from app.contracts.persistence import PersistenceError, SessionNotFound
from app.main import create_app
from app.repositories.sessions import SessionRepository
from app.services.session_titles import NothingToTitle, SessionTitleService, TitleError
from app.services.voice.registry import SessionRegistry


class SessionsApiTests(unittest.TestCase):
    def make_client(self):
        app = create_app()
        persistence = Mock(spec=SessionRepository)
        app.state.session_repository = persistence
        record = {
            "id": uuid4(),
            "title": None,
            "summary": None,
            "status": "active",
            "created_at": datetime.now(UTC),
            "started_at": datetime.now(UTC),
            "ended_at": None,
            "duration_seconds": 0,
            "message_count": 0,
            "scores": {"grammar": 72, "vocabulary": None, "fluency": 64},
        }
        persistence.create_session.return_value = record
        persistence.list_sessions.return_value = [record]
        persistence.get_session.return_value = record
        registry = Mock(spec=SessionRegistry)
        registry.live_for_database.return_value = None
        app.state.session_registry = registry
        self.registry = registry
        titles = Mock(spec=SessionTitleService)
        app.state.session_title_service = titles
        self.titles = titles
        client = TestClient(app)
        self.addCleanup(client.close)
        return client, persistence, record

    def test_create_and_list_routes_return_session_summaries(self):
        client, persistence, record = self.make_client()
        created = client.post("/api/voice/sessions", json={"title": None})
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["id"], str(record["id"]))
        persistence.create_session.assert_awaited_once_with(None)
        listed = client.get("/api/voice/sessions")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json(), [created.json()])

    def test_database_failure_is_returned_as_service_unavailable(self):
        client, persistence, _ = self.make_client()
        persistence.list_sessions.side_effect = PersistenceError("Storage temporarily unavailable.")
        response = client.get("/api/voice/sessions")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Storage temporarily unavailable."})

    def test_invalid_title_is_rejected_before_storage(self):
        client, persistence, _ = self.make_client()
        response = client.post("/api/voice/sessions", json={"title": "x" * 201})
        self.assertEqual(response.status_code, 422)
        persistence.create_session.assert_not_awaited()

    def test_get_returns_one_session_and_missing_sessions_are_not_found(self):
        client, persistence, record = self.make_client()
        response = client.get(f"/api/voice/sessions/{record['id']}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["summary"], None)
        persistence.get_session.side_effect = SessionNotFound("This conversation no longer exists.")
        self.assertEqual(client.get(f"/api/voice/sessions/{record['id']}").status_code, 404)
        self.assertEqual(client.get("/api/voice/sessions/not-a-uuid").status_code, 422)

    def test_lesson_identity_is_included_in_lists_and_details_even_after_renaming(self):
        client, persistence, record = self.make_client()
        record.update(lesson_id="linking-ideas", title="My renamed conversation")
        listed = client.get("/api/voice/sessions").json()
        detail = client.get(f"/api/voice/sessions/{record['id']}").json()
        self.assertEqual(listed[0]["lesson_id"], "linking-ideas")
        self.assertEqual(detail["lesson_id"], "linking-ideas")
        persistence.rename.return_value = record
        renamed = client.patch(f"/api/voice/sessions/{record['id']}", json={"title": "Another name"})
        self.assertEqual(renamed.json()["lesson_id"], "linking-ideas")

    def test_rename_cleans_the_title_and_rejects_blank_or_long_titles(self):
        client, persistence, record = self.make_client()
        persistence.rename.return_value = {**record, "title": "Job Interview"}
        response = client.patch(
            f"/api/voice/sessions/{record['id']}", json={"title": '  "Job   Interview." '}
        )
        self.assertEqual(response.status_code, 200)
        persistence.rename.assert_awaited_once_with(record["id"], "Job Interview")
        self.assertEqual(response.json()["title"], "Job Interview")
        for title in ("   ", "x" * 81):
            with self.subTest(title=title):
                self.assertEqual(
                    client.patch(f"/api/voice/sessions/{record['id']}", json={"title": title}).status_code,
                    422,
                )
        persistence.rename.assert_awaited_once()

    def test_regenerate_maps_title_failures(self):
        client, _, record = self.make_client()
        self.titles.regenerate.return_value = {**record, "title": "Weekend Plans", "summary": "Talked."}
        url = f"/api/voice/sessions/{record['id']}/title"
        response = client.post(url)
        self.assertEqual((response.status_code, response.json()["title"]), (200, "Weekend Plans"))
        for error, status in (
            (NothingToTitle("Say something first."), 422),
            (TitleError("A title could not be generated."), 502),
            (SessionNotFound("Gone."), 404),
            (PersistenceError("Unavailable."), 503),
        ):
            with self.subTest(status=status):
                self.titles.regenerate.side_effect = error
                self.assertEqual(client.post(url).status_code, status)

    def test_delete_removes_closed_sessions_and_refuses_open_ones(self):
        client, persistence, record = self.make_client()
        url = f"/api/voice/sessions/{record['id']}"
        self.assertEqual(client.delete(url).status_code, 204)
        persistence.delete_session.assert_awaited_once_with(record["id"])
        persistence.delete_session.side_effect = SessionNotFound("Gone.")
        self.assertEqual(client.delete(url).status_code, 404)
        self.registry.live_for_database.return_value = object()
        response = client.delete(url)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(persistence.delete_session.await_count, 2)
