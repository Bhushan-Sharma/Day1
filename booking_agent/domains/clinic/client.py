"""Clinic Management API client (talks to the mock or the real clinic backend)."""
from __future__ import annotations

from typing import Any, Dict, Optional

from ...integrations import BaseApiClient


class ClinicApiClient(BaseApiClient):
    service_name = "Clinic Management API"

    async def appointment_types(self) -> Dict[str, Any]:
        return await self.request("GET", "/appointment-types")

    async def providers(self, specialty: Optional[str] = None, appointment_type_id: Optional[str] = None):
        return await self.request(
            "GET", "/providers", params={"specialty": specialty, "appointment_type_id": appointment_type_id}
        )

    async def availability(
        self,
        appointment_type_id: str,
        date_from: str,
        date_to: Optional[str] = None,
        provider_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        return await self.request(
            "GET",
            "/availability",
            params={
                "appointment_type_id": appointment_type_id,
                "date_from": date_from,
                "date_to": date_to,
                "provider_id": provider_id,
            },
        )

    async def lookup_patient(self, date_of_birth: str, phone: Optional[str] = None, email: Optional[str] = None):
        return await self.request(
            "GET", "/patients/lookup", params={"date_of_birth": date_of_birth, "phone": phone, "email": email}
        )

    async def create_appointment(self, payload: Dict[str, Any], idempotency_key: str) -> Dict[str, Any]:
        return await self.request("POST", "/appointments", json=payload, headers={"Idempotency-Key": idempotency_key})

    async def get_appointment(self, appointment_id: str) -> Dict[str, Any]:
        return await self.request("GET", f"/appointments/{appointment_id}")
