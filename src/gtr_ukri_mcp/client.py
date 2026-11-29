"""GtR API v3 client: HTTP plumbing shared by all tools."""

from __future__ import annotations

from typing import Any

import httpx

BASE_URL = "https://gtr.ukri.org/api/v3"
RATE_LIMIT_PER_SECOND = 10
# OpenSearch deep-pagination limit documented by the API.
MAX_TOTAL_RECORDS = 10_000

_USER_AGENT = "gtr-ukri-mcp/0.1.0"


class GtrApiError(Exception):
    """Upstream GtR API returned an error response."""

    def __init__(self, status_code: int, message: str, correlation_id: str | None = None):
        self.status_code = status_code
        self.correlation_id = correlation_id
        super().__init__(message)


class GtrClient:
    """Thin async client for the Gateway to Research API v3.

    The API is open: no authentication, no API key. Rate limit is
    10 requests/second per user; this client is single-threaded per
    tool call so it relies on callers not fanning out aggressively.
    """

    def __init__(self, base_url: str = BASE_URL, timeout: float = 30.0):
        self._base_url = base_url.rstrip("/")
        self._http = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=timeout,
            headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
            follow_redirects=True,
        )

    async def __aenter__(self) -> GtrClient:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """GET a JSON resource, raising GtrApiError on non-2xx responses."""
        clean = {k: v for k, v in (params or {}).items() if v is not None}
        response = await self._http.get(path, params=clean)
        if response.status_code >= 400:
            raise _error_from_response(response)
        return response.json()


def _error_from_response(response: httpx.Response) -> GtrApiError:
    try:
        body = response.json()
    except ValueError:
        return GtrApiError(response.status_code, f"GtR API returned HTTP {response.status_code}")
    message = (
        body.get("errorMessage")
        or body.get("detailedDescription")
        or f"GtR API returned HTTP {response.status_code}"
    )
    return GtrApiError(
        response.status_code,
        str(message),
        correlation_id=body.get("correlationId"),
    )
