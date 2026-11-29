"""Read-only OpenRouter usage information for the dashboard."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

import httpx

from app.lib.provider_urls import OPENROUTER_URL


class OpenRouterUsageError(RuntimeError):
    """Raised when OpenRouter usage cannot be read safely."""


@dataclass(frozen=True)
class OpenRouterCredits:
    credits_remaining: float
    credits_used: float


class OpenRouterUsageClient:
    """Fetch the current key's usage without exposing provider details."""

    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
        *,
        api_key: Callable[[], str | None],
        base_url: str = OPENROUTER_URL,
    ) -> None:
        self._client = client
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    async def get_credits(self) -> OpenRouterCredits:
        try:
            api_key = self._api_key()
        except RuntimeError as error:
            raise OpenRouterUsageError("OpenRouter credits are unavailable.") from error
        if not api_key:
            raise OpenRouterUsageError("OpenRouter credits are unavailable.")

        client = self._client
        owns_client = client is None
        if owns_client:
            client = httpx.AsyncClient(timeout=httpx.Timeout(10, connect=3))
        try:
            response = await client.get(
                f"{self._base_url}/key",
                headers={"Authorization": f"Bearer {api_key}"},
            )
            response.raise_for_status()
            return self._parse(response.json())
        except OpenRouterUsageError:
            raise
        except (httpx.HTTPError, ValueError, TypeError, KeyError, InvalidOperation) as error:
            raise OpenRouterUsageError("OpenRouter credits are unavailable.") from error
        finally:
            if owns_client:
                await client.aclose()

    @staticmethod
    def _parse(payload: Any) -> OpenRouterCredits:
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict):
            raise OpenRouterUsageError("OpenRouter credits are unavailable.")
        return OpenRouterCredits(
            credits_remaining=_round_usd(data.get("limit_remaining")),
            credits_used=_round_usd(data.get("usage")),
        )


def _round_usd(value: Any) -> float:
    if isinstance(value, bool) or value is None:
        raise OpenRouterUsageError("OpenRouter credits are unavailable.")
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise OpenRouterUsageError("OpenRouter credits are unavailable.") from None
    if not amount.is_finite() or amount < 0:
        raise OpenRouterUsageError("OpenRouter credits are unavailable.")
    return float(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
