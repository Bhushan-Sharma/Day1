"""Shared HTTP client and base class for external provider adapters (Phase 5+).

Adapters translate HTTP failures into ToolError so the executor can decide whether to
retry: timeouts, connection errors, 429 and 5xx are retryable; other 4xx are not."""

from functools import lru_cache
from typing import Any

import httpx

from app.core.config import get_settings
from app.tools.base import ToolError


@lru_cache
def get_http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=httpx.Timeout(10.0, connect=5.0),
        limits=httpx.Limits(max_connections=50, max_keepalive_connections=20),
        headers={"User-Agent": get_settings().http_user_agent},
        follow_redirects=False,
    )


class ProviderAdapter:
    """Base for one external API. Subclasses set `name` and `base_url` and call `get_json`."""

    name: str = "provider"
    base_url: str = ""

    def __init__(self, client: httpx.AsyncClient | None = None):
        self.client = client or get_http_client()

    async def get_json(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        request_timeout: float | None = None,
    ) -> Any:
        return await self._request(
            "GET", path, params=params, headers=headers, request_timeout=request_timeout
        )

    async def post_json(
        self,
        path: str,
        *,
        body: dict[str, Any],
        headers: dict[str, str] | None = None,
        request_timeout: float | None = None,
    ) -> Any:
        return await self._request(
            "POST", path, json=body, headers=headers, request_timeout=request_timeout
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        request_timeout: float | None = None,
    ) -> Any:
        try:
            resp = await self.client.request(
                method,
                self.base_url + path,
                params=params,
                json=json,
                headers=headers,
                timeout=(
                    request_timeout if request_timeout is not None else httpx.USE_CLIENT_DEFAULT
                ),
            )
        except httpx.TimeoutException as exc:
            raise ToolError("provider_timeout", f"{self.name} timed out.", retryable=True) from exc
        except httpx.TransportError as exc:
            raise ToolError(
                "provider_unreachable", f"{self.name} is unreachable.", retryable=True
            ) from exc
        if resp.status_code == 429 or resp.status_code >= 500:
            raise ToolError(
                "provider_unavailable",
                f"{self.name} is temporarily unavailable ({resp.status_code}).",
                retryable=True,
            )
        if resp.status_code >= 400:
            raise ToolError(
                "provider_rejected", f"{self.name} rejected the request ({resp.status_code})."
            )
        try:
            return resp.json()
        except ValueError as exc:
            raise ToolError(
                "invalid_provider_response", f"{self.name} returned invalid JSON."
            ) from exc
