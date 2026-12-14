"""Clinic appointment booking agent built with the OpenAI Agents SDK.

Setup:
    pip install openai-agents python-dotenv
    Choose a model provider with PROVIDER in your .env file (see README steps):
      PROVIDER=gemini  + GEMINI_API_KEY=...   (free tier from Google AI Studio)
      PROVIDER=ollama  (free, runs locally, no key)
      PROVIDER=openai  + OPENAI_API_KEY=...   (paid)
    python clinic_agent.py
"""
import os
import re
import secrets
import sqlite3
from datetime import date, datetime, timedelta

from openai import AsyncOpenAI

from agents import (Agent, OpenAIChatCompletionsModel, RunContextWrapper, Runner,
                    SQLiteSession, function_tool, set_tracing_disabled)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

DB_PATH = "clinic.db"
PROVIDER = os.getenv("PROVIDER", "openai").lower()


def build_model():
    """Return the model for the chosen provider. MODEL env var overrides the default name."""
    if PROVIDER == "openai":
        return os.getenv("MODEL", "gpt-4.1-mini")
    set_tracing_disabled(True)  # tracing needs an OpenAI key, so turn it off for other providers
    if PROVIDER == "gemini":
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise SystemExit("GEMINI_API_KEY is not set. Add it to your .env file.")
        client = AsyncOpenAI(api_key=key,
                             base_url="https://generativelanguage.googleapis.com/v1beta/openai/")
        name = os.getenv("MODEL", "gemini-flash-latest")
    elif PROVIDER == "ollama":
        client = AsyncOpenAI(api_key="ollama", base_url="http://localhost:11434/v1")
        name = os.getenv("MODEL", "qwen2.5:7b")
    else:
        raise SystemExit(f"Unknown PROVIDER '{PROVIDER}'. Use openai, gemini or ollama.")
    return OpenAIChatCompletionsModel(model=name, openai_client=client)

DOCTORS = {
    "gm": {"name": "Dr. Meera Sethi", "specialty": "General medicine", "days": [0, 1, 2, 3, 4, 5]},
    "dn": {"name": "Dr. Arjun Bedi", "specialty": "Dentistry", "days": [0, 1, 2, 3, 4, 5]},
    "dm": {"name": "Dr. Kavita Rao", "specialty": "Dermatology", "days": [0, 2, 4]},
    "pd": {"name": "Dr. Imran Khan", "specialty": "Pediatrics", "days": [0, 1, 3, 4, 5]},
    "or": {"name": "Dr. Harpreet Gill", "specialty": "Orthopedics", "days": [1, 3, 5]},
}  # days use Python weekday(): Monday=0 ... Sunday=6
SLOTS = [f"{m // 60:02d}:{m % 60:02d}" for m in list(range(540, 780, 30)) + list(range(960, 1080, 30))]


# ---------- storage ----------
def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute(
        """CREATE TABLE IF NOT EXISTS appointments (
            ref TEXT PRIMARY KEY, doctor_id TEXT, day TEXT, time TEXT,
            patient TEXT, phone TEXT, UNIQUE (doctor_id, day, time))"""
    )
    return con


def _clean_phone(phone: str) -> str | None:
    digits = re.sub(r"\D", "", phone)
    digits = re.sub(r"^(91|0)(?=\d{10}$)", "", digits)
    return digits if len(digits) == 10 else None


def _check_day(doctor_id: str, day: str) -> tuple[date | None, str | None]:
    if doctor_id not in DOCTORS:
        return None, "Unknown doctor_id. Call list_doctors first."
    try:
        d = datetime.strptime(day, "%Y-%m-%d").date()
    except ValueError:
        return None, "Date must be in YYYY-MM-DD format."
    if d <= date.today() or d > date.today() + timedelta(days=30):
        return None, "Bookings are open from tomorrow up to 30 days ahead."
    if d.weekday() not in DOCTORS[doctor_id]["days"]:
        return None, f"{DOCTORS[doctor_id]['name']} does not see patients on that weekday."
    return d, None


# ---------- tools ----------
@function_tool
def list_doctors(specialty: str | None = None) -> list[dict]:
    """List the clinic's doctors, optionally filtered by specialty.

    Args:
        specialty: Optional specialty, e.g. "Dentistry" or "Dermatology".
    """
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    return [
        {"doctor_id": k, "name": v["name"], "specialty": v["specialty"],
         "days": [names[i] for i in v["days"]]}
        for k, v in DOCTORS.items()
        if not specialty or specialty.lower() in v["specialty"].lower()
    ]


@function_tool
def get_available_slots(doctor_id: str, day: str) -> dict:
    """Get free 30-minute slots for a doctor on a date.

    Args:
        doctor_id: Id from list_doctors.
        day: Date as YYYY-MM-DD.
    """
    _, err = _check_day(doctor_id, day)
    if err:
        return {"error": err}
    with db() as con:
        taken = {r["time"] for r in con.execute(
            "SELECT time FROM appointments WHERE doctor_id=? AND day=?", (doctor_id, day))}
    return {"day": day, "free_slots": [s for s in SLOTS if s not in taken]}


@function_tool
def book_appointment(doctor_id: str, day: str, time: str, patient_name: str, phone: str) -> dict:
    """Book an appointment. Only call after the patient has confirmed all details.

    Args:
        doctor_id: Id from list_doctors.
        day: Date as YYYY-MM-DD.
        time: Slot start in 24-hour HH:MM, taken from get_available_slots.
        patient_name: Patient's full name.
        phone: Patient's 10-digit mobile number.
    """
    _, err = _check_day(doctor_id, day)
    if err:
        return {"error": err}
    if time not in SLOTS:
        return {"error": "Invalid time. Use a slot from get_available_slots."}
    number = _clean_phone(phone)
    if not number or len(patient_name.strip()) < 2:
        return {"error": "Need a valid patient name and 10-digit mobile number."}
    ref = "CL-" + "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(4))
    try:
        with db() as con:
            con.execute("INSERT INTO appointments VALUES (?,?,?,?,?,?)",
                        (ref, doctor_id, day, time, patient_name.strip(), number))
    except sqlite3.IntegrityError:
        return {"error": "That slot was just taken. Offer other free slots."}
    return {"status": "booked", "reference": ref, "doctor": DOCTORS[doctor_id]["name"],
            "day": day, "time": time}


@function_tool
def find_appointments(phone: str) -> list[dict]:
    """Find upcoming appointments for a mobile number.

    Args:
        phone: Patient's 10-digit mobile number.
    """
    number = _clean_phone(phone)
    if not number:
        return [{"error": "Invalid phone number."}]
    with db() as con:
        rows = con.execute(
            "SELECT ref, doctor_id, day, time FROM appointments WHERE phone=? AND day>=? ORDER BY day, time",
            (number, date.today().isoformat())).fetchall()
    return [{"reference": r["ref"], "doctor": DOCTORS[r["doctor_id"]]["name"],
             "day": r["day"], "time": r["time"]} for r in rows]


@function_tool
def cancel_appointment(reference: str, phone: str) -> dict:
    """Cancel an appointment. Requires the reference AND the phone it was booked with.

    Args:
        reference: Booking reference like CL-4F7K.
        phone: Mobile number used for the booking.
    """
    number = _clean_phone(phone)
    with db() as con:
        cur = con.execute("DELETE FROM appointments WHERE ref=? AND phone=?",
                          (reference.strip().upper(), number))
    return {"status": "cancelled"} if cur.rowcount else {
        "error": "No booking matches that reference and phone number."}


# ---------- agent ----------
def instructions(ctx: RunContextWrapper, agent: Agent) -> str:
    return f"""You are Asha, the booking assistant for Lakeview Family Clinic.
Today is {date.today():%A, %d %B %Y}. The clinic is open Mon-Sat, 9:00-13:00 and 16:00-18:00.

You can book, look up and cancel appointments using your tools. Never invent doctors,
slots or references; always use tool results.

Booking flow:
1. Work out the right department from the patient's words (ask if unclear).
2. Ask which day suits them, then call get_available_slots and offer a few times.
3. Collect the patient's full name and 10-digit mobile number.
4. Read back doctor, date, time, name and number, and ask for a clear yes.
5. Only then call book_appointment, and share the reference.

Rules:
- Convert relative dates ("next Tuesday") to YYYY-MM-DD yourself. Show dates to patients in plain words and 12-hour time.
- Bookings run from tomorrow up to 30 days ahead; no same-day booking.
- To cancel, you need both the reference and the phone number.
- You do not give medical advice or diagnoses. For emergencies (chest pain, trouble breathing,
  heavy bleeding, unconsciousness), tell the patient to call emergency services right away.
- Keep replies short and friendly."""


booking_agent = Agent(
    name="Asha",
    instructions=instructions,
    model=build_model(),
    tools=[list_doctors, get_available_slots, book_appointment, find_appointments, cancel_appointment],
)


def main() -> None:
    # One session per patient/chat keeps conversation history across turns.
    session = SQLiteSession(f"chat-{secrets.token_hex(4)}", "clinic_sessions.db")
    print("Asha: Hi, I'm Asha. How can I help you today? (type 'quit' to exit)")
    while True:
        text = input("You: ").strip()
        if text.lower() in {"quit", "exit"}:
            break
        if not text:
            continue
        result = Runner.run_sync(booking_agent, text, session=session)
        print(f"Asha: {result.final_output}")


if __name__ == "__main__":
    main()