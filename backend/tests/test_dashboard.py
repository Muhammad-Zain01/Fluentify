"""Dashboard OpenRouter credits contract tests."""

import unittest
from unittest.mock import Mock

import httpx
from fastapi.testclient import TestClient

from app.lib.llm.openrouter_usage import OpenRouterUsageClient, OpenRouterUsageError
from app.main import create_app


class DashboardCreditsTests(unittest.IsolatedAsyncioTestCase):
    async def test_maps_and_rounds_current_key_usage(self):
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.url.path, "/api/v1/key")
            self.assertEqual(request.headers["authorization"], "Bearer test-key")
            return httpx.Response(200, json={"data": {"limit_remaining": 74.567, "usage": 25.504}})

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            credits = await OpenRouterUsageClient(
                client, api_key="test-key", base_url="https://openrouter.ai/api/v1"
            ).get_credits()
        finally:
            await client.aclose()
        self.assertEqual(credits.credits_remaining, 74.57)
        self.assertEqual(credits.credits_used, 25.50)

    async def test_rejects_missing_or_malformed_credit_values(self):
        for payload in [
            {"data": {"limit_remaining": None, "usage": 1}},
            {"data": {"limit_remaining": "not-a-number", "usage": 1}},
            {"invalid": True},
        ]:
            client = httpx.AsyncClient(
                transport=httpx.MockTransport(
                    lambda request, payload=payload: httpx.Response(200, json=payload)
                )
            )
            try:
                with self.assertRaisesRegex(OpenRouterUsageError, "OpenRouter credits are unavailable"):
                    await OpenRouterUsageClient(client, api_key="test-key").get_credits()
            finally:
                await client.aclose()

    async def test_provider_failure_is_safe(self):
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(503, text="private provider details")
            )
        )
        try:
            with self.assertRaisesRegex(OpenRouterUsageError, "OpenRouter credits are unavailable"):
                await OpenRouterUsageClient(client, api_key="test-key").get_credits()
        finally:
            await client.aclose()

    async def test_missing_api_key_is_safe(self):
        with self.assertRaisesRegex(OpenRouterUsageError, "OpenRouter credits are unavailable"):
            await OpenRouterUsageClient(api_key="").get_credits()


class DashboardCreditsApiTests(unittest.TestCase):
    def test_returns_only_two_credits_fields(self):
        app = create_app()
        service = Mock()
        service.get_credits = _async_result(74.57, 25.50)
        app.state.usage_reader = service
        response = TestClient(app).get("/api/dashboard/openrouter-credits")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"creditsRemaining": 74.57, "creditsUsed": 25.5})
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_unavailable_service_returns_503(self):
        response = TestClient(create_app()).get("/api/dashboard/openrouter-credits")
        self.assertEqual(response.status_code, 503)


def _async_result(remaining: float, used: float):
    async def result():
        from app.lib.llm.openrouter_usage import OpenRouterCredits

        return OpenRouterCredits(remaining, used)

    return result
