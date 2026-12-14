"""API Integration Layer: thin async HTTP base client with uniform error mapping.

Each business has its own client subclass (domains/*/client.py). Clients talk
to whatever base URL they are given - the in-process MOCK services by default,
or the real backends when CLINIC_API_URL / FLOURISH_API_URL are configured.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

import httpx


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details or {}

    @property
    def retryable(self) -> bool:
        return self.status in (0, 408, 429) or self.status >= 500


class BaseApiClient:
    service_name = "backend"

    def __init__(self, http: httpx.AsyncClient):
        self.http = http

    async def request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        clean_params = {k: v for k, v in (params or {}).items() if v is not None}
        try:
            resp = await self.http.request(method, path, params=clean_params, json=json, headers=headers)
        except httpx.TimeoutException as exc:
            raise ApiError(408, "backend_timeout", f"{self.service_name} timed out: {exc}") from exc
        except httpx.HTTPError as exc:
            raise ApiError(0, "backend_unreachable", f"{self.service_name} is unreachable: {exc}") from exc

        try:
            body = resp.json()
        except ValueError:
            body = {}
        if resp.status_code >= 400:
            err = body.get("error") if isinstance(body, dict) else None
            if isinstance(err, dict):
                raise ApiError(resp.status_code, err.get("code", "error"), err.get("message", ""), err.get("details"))
            detail = body.get("detail") if isinstance(body, dict) else None
            raise ApiError(resp.status_code, "request_rejected", str(detail or resp.text)[:500])
        return body

    async def aclose(self) -> None:
        await self.http.aclose()
