"""Business-agnostic prepare -> confirm -> commit mechanics.

1. A ``prepare_*`` tool validates the request against live backend data and
   stores the exact payload as a PendingBooking (the LLM cannot alter it later).
2. The agent shows the summary and asks the user to confirm.
3. A ``create_*`` tool may only commit the stored pending booking, and only if
   the user's latest message - sent in a later turn - is an explicit "yes".
4. Every commit carries an idempotency key so retries and duplicate requests
   never create a second booking.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any, Dict, Optional

from .conversation import PendingBooking, Session
from .guards import is_explicit_confirmation
from .tools import fail


def create_pending(session: Session, environment: str, payload: Dict[str, Any], summary: Dict[str, Any]) -> PendingBooking:
    fingerprint = json.dumps({"env": environment, "payload": payload, "session": session.id}, sort_keys=True)
    pending = PendingBooking(
        id=f"pb_{uuid.uuid4().hex[:8]}",
        environment=environment,
        payload=payload,
        summary=summary,
        idempotency_key=hashlib.sha256(fingerprint.encode()).hexdigest()[:32],
        prepared_turn=session.turn,
    )
    session.pending = pending
    return pending


def previously_committed(session: Session, pending_booking_id: str) -> Optional[Dict[str, Any]]:
    key = session.pending_index.get(pending_booking_id)
    return session.completed.get(key) if key else None


def commit_precheck(session: Session, environment: str, pending_booking_id: str) -> Optional[Dict[str, Any]]:
    """Returns an error result if committing is not allowed, else None."""
    pending = session.pending
    if pending is None:
        return fail(
            "no_pending_booking",
            "There is no prepared booking. Collect the details, call the prepare tool, show the summary "
            "and get the user's explicit confirmation first.",
        )
    if pending.environment != environment:
        return fail("environment_mismatch", "The prepared booking belongs to a different business environment.")
    if pending_booking_id != pending.id:
        return fail(
            "pending_booking_mismatch",
            f"pending_booking_id must be '{pending.id}' (the most recently prepared booking). "
            "If details changed, prepare again and re-confirm with the user.",
        )
    if session.turn <= pending.prepared_turn or not is_explicit_confirmation(session.last_user_message):
        return fail(
            "confirmation_required",
            "The user has not explicitly confirmed this booking. Show the booking summary and wait for "
            "a clear 'yes' in the user's next message before calling this tool.",
        )
    return None


def record_commit(session: Session, booking: Dict[str, Any]) -> None:
    pending = session.pending
    assert pending is not None
    session.completed[pending.idempotency_key] = booking
    session.pending_index[pending.id] = pending.idempotency_key
    session.pending = None
