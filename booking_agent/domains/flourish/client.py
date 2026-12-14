"""Flourish API client (talks to the mock or the real Flourish backend)."""
from __future__ import annotations

from typing import Any, Dict, Optional

from ...integrations import BaseApiClient


class FlourishApiClient(BaseApiClient):
    service_name = "Flourish API"

    async def classes(self, category: Optional[str] = None) -> Dict[str, Any]:
        return await self.request("GET", "/classes", params={"category": category})

    async def class_details(self, class_id: str) -> Dict[str, Any]:
        return await self.request("GET", f"/classes/{class_id}")

    async def sessions(
        self,
        date_from: str,
        date_to: Optional[str] = None,
        class_id: Optional[str] = None,
        category: Optional[str] = None,
        only_bookable: bool = False,
    ) -> Dict[str, Any]:
        return await self.request(
            "GET",
            "/sessions",
            params={
                "date_from": date_from,
                "date_to": date_to,
                "class_id": class_id,
                "category": category,
                "only_bookable": "true" if only_bookable else None,
            },
        )

    async def lookup_customer(self, email: str) -> Dict[str, Any]:
        return await self.request("GET", "/customers/lookup", params={"email": email})

    async def create_booking(self, payload: Dict[str, Any], idempotency_key: str) -> Dict[str, Any]:
        return await self.request("POST", "/bookings", json=payload, headers={"Idempotency-Key": idempotency_key})

    async def get_booking(self, booking_id: str) -> Dict[str, Any]:
        return await self.request("GET", f"/bookings/{booking_id}")
