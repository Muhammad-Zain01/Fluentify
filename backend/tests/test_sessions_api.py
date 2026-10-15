"""Regression coverage for the session routes used by the frontend."""

import unittest
from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient

from app.contracts.persistence import PersistenceError
from app.main import create_app
from app.repositories.sessions import SessionRepository


class SessionsApiTests(unittest.TestCase):
    def make_client(self):
        app = create_app()
        persistence = Mock(spec=SessionRepository)
        app.state.session_repository = persistence
        record = {
            "id": uuid4(),
            "title": None,
            "status": "active",
            "created_at": datetime.now(UTC),
            "started_at": datetime.now(UTC),
            "ended_at": None,
            "duration_seconds": 0,
            "message_count": 0,
        }
        persistence.create_session.return_value = record
        persistence.list_sessions.return_value = [record]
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
