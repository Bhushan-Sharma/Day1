"""MOCK backend services for the Clinic and Flourish environments.

Replace these with the real systems by pointing CLINIC_API_URL / FLOURISH_API_URL
at the real services (and adapting the API clients in booking_agent/domains/*/client.py
if their contracts differ).
"""
from .clinic_api import create_clinic_app
from .flourish_api import create_flourish_app

__all__ = ["create_clinic_app", "create_flourish_app"]
