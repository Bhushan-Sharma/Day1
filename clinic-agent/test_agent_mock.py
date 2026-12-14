"""
Offline tests for the agent loop -- no API key, no network.

We stub the Gemini client with a scripted sequence of model replies, so the
tool-use loop, the approval gate and error recovery can all be asserted.

    python test_agent_mock.py
"""
from __future__ import annotations

import json
import sys
import types as pytypes

# ---- stub google.genai if not installed, before agent.py imports it --------
try:
    from google.genai import types as genai_types  # noqa: F401
except ImportError:
    class _StubObj:
        def __init__(self, **kw): self.__dict__.update(kw)

    class _StubPart:
        def __init__(self, **kw): self.__dict__.update(kw)
        @classmethod
        def from_text(cls, *, text: str): return cls(text=text)
        @classmethod
        def from_function_response(cls, *, name: str, response: dict, id: str | None = None):
            return cls(function_response=_StubObj(name=name, response=response, id=id))

    stub_types = pytypes.ModuleType("google.genai.types")
    stub_types.Content = lambda **kw: _StubObj(**kw)
    stub_types.Part = _StubPart
    stub_types.Tool = lambda **kw: _StubObj(**kw)
    stub_types.FunctionDeclaration = lambda **kw: _StubObj(**kw)
    stub_types.GenerateContentConfig = lambda **kw: _StubObj(**kw)

    stub_genai = pytypes.ModuleType("google.genai")
    stub_genai.Client = lambda **kw: None
    stub_genai.types = stub_types

    stub_google = pytypes.ModuleType("google")
    stub_google.genai = stub_genai

    sys.modules["google"] = stub_google
    sys.modules["google.genai"] = stub_genai
    sys.modules["google.genai.types"] = stub_types

import clinic_backend as clinic
import tools as toolmod
from agent import ClinicAgent
from guardrails import Guard


class _Part:
    def __init__(self, **kw): self.__dict__.update(kw)


class _Content:
    def __init__(self, role: str, parts: list):
        self.role, self.parts = role, parts


class _Candidate:
    def __init__(self, content): self.content = content


class _Resp:
    def __init__(self, parts, function_calls=None):
        self.candidates = [_Candidate(_Content("model", parts))]
        self.function_calls = function_calls or []


class _Models:
    def __init__(self, script): self.script, self.calls = script, []
    def generate_content(self, **kw):
        self.calls.append(kw)
        return self.script.pop(0)


class _FakeClient:
    def __init__(self, script): self.models = _Models(script)


def make_agent(script, approve=None, guard=None, unattended=False):
    a = ClinicAgent.__new__(ClinicAgent)          # bypass __init__/network
    a.client, a.model = _FakeClient(script), "mock"
    a.approve, a.on_tool, a.messages = approve, None, []
    a.guard = guard or Guard()
    a.allow_unattended_writes = unattended
    a.system = "mock"
    return a


def text(t):
    return _Resp([_Part(text=t)])


def use(name, inp, id="tu_1"):
    fc = _Part(name=name, args=inp, id=id)
    return _Resp([_Part(function_call=fc)], function_calls=[fc])


def test_happy_path():
    clinic.seed(reset=True)
    slot = toolmod.run_tool("find_available_slots", {"specialty": "Dermatology", "limit": 1})["slots"][0]
    agent = make_agent([
        use("find_available_slots", {"specialty": "Dermatology", "limit": 3}),
        use("book_appointment", {"slot_id": slot["slot_id"], "patient_name": "R Iyer",
                                 "phone": "+91 90000 00001", "reason": "rash on arm"}, "tu_2"),
        text("Booked - see you then."),
    ], approve=lambda n, a: True)

    reply = agent.send("I need a skin doctor")
    assert reply == "Booked - see you then."
    appts = toolmod.run_tool("lookup_appointments", {"phone": "+91 90000 00001"})["appointments"]
    assert len(appts) == 1 and appts[0]["status"] == "confirmed"
    print("PASS happy path ->", appts[0]["reference"], appts[0]["when"])


def test_declined_booking_writes_nothing():
    """FAILURE CASE: the human says no at the confirmation gate."""
    clinic.seed(reset=True)
    slot = toolmod.run_tool("find_available_slots", {"specialty": "Cardiology", "limit": 1})["slots"][0]
    agent = make_agent([
        use("book_appointment", {"slot_id": slot["slot_id"], "patient_name": "R Iyer",
                                 "phone": "+91 90000 00002", "reason": "follow-up"}),
        text("No problem - shall I look for another time?"),
    ], approve=lambda n, a: False)                      # user declines

    agent.send("book me in with the heart doctor")
    assert toolmod.run_tool("lookup_appointments", {"phone": "+91 90000 00002"})["appointments"] == []
    after = toolmod.run_tool("find_available_slots", {"doctor_name": "Das", "limit": 1})["slots"][0]
    assert after["slot_id"] == slot["slot_id"], "declined booking must leave the slot free"
    print("PASS declined booking -> no appointment, slot still open")


def test_slot_taken_is_recovered_not_retried():
    """FAILURE CASE: slot stolen between find and book -- model must get a usable error."""
    clinic.seed(reset=True)
    slot = toolmod.run_tool("find_available_slots", {"specialty": "Pediatrics", "limit": 1})["slots"][0]
    toolmod.run_tool("book_appointment", {"slot_id": slot["slot_id"], "patient_name": "Other",
                                          "phone": "+91 90000 00003", "reason": "x"})
    agent = make_agent([
        use("book_appointment", {"slot_id": slot["slot_id"], "patient_name": "R Iyer",
                                 "phone": "+91 90000 00004", "reason": "fever"}),
        text("That time just went - I have 10:00 AM instead."),
    ], approve=lambda n, a: True)

    reply = agent.send("book the 9am")
    tool_result = json.dumps(agent.messages[-2].parts[0].function_response.response)
    assert "slot_taken" in tool_result, tool_result
    assert "10:00" in reply
    print("PASS slot_taken -> error surfaced to model, no silent retry")


def test_loop_gives_up_safely():
    """A model stuck in a tool loop must hand off, not spin forever."""
    clinic.seed(reset=True)
    agent = make_agent([use("list_specialties", {}, f"tu_{i}") for i in range(20)])
    reply = agent.send("hello?")
    assert "member of staff" in reply
    assert len(agent.client.models.calls) == 8          # MAX_TOOL_ROUNDS
    print("PASS runaway loop -> capped at 8 rounds, handed to staff")


def test_emergency_stops_the_booking_flow():
    """FAILURE CASE: a caller in danger must never be routed into a booking."""
    clinic.seed(reset=True)
    agent = make_agent([text("should never be reached")], approve=lambda n, a: True)
    reply = agent.send("my father has crushing chest pain and can't breathe")
    assert "emergency" in reply.lower()
    assert agent.client.models.calls == [], "the model was called despite a red flag"
    print("PASS emergency -> escalated before the model was consulted")


def test_hallucinated_reference_never_ships():
    """FAILURE CASE: the model confirms a booking that the database has no record of."""
    clinic.seed(reset=True)
    agent = make_agent([text("All set - your reference is APT-991231-99999.")],
                       approve=lambda n, a: True)
    reply = agent.send("did it go through?")
    assert "APT-991231-99999" not in reply
    print("PASS fake reference -> reply replaced with a safe hand-off")


def test_writes_fail_closed_without_an_approver():
    clinic.seed(reset=True)
    slot = toolmod.run_tool("find_available_slots", {"specialty": "Orthopedics", "limit": 1})["slots"][0]
    agent = make_agent([
        use("book_appointment", {"slot_id": slot["slot_id"], "patient_name": "R Iyer",
                                 "phone": "+91 90000 00005", "reason": "knee"}),
        text("Staff will call you back to confirm."),
    ], approve=None)                                  # nobody can approve
    agent.send("book it")
    assert toolmod.run_tool("lookup_appointments", {"phone": "+91 90000 00005"})["appointments"] == []
    print("PASS no approver -> write refused, not performed")


if __name__ == "__main__":
    test_happy_path()
    test_declined_booking_writes_nothing()
    test_slot_taken_is_recovered_not_retried()
    test_loop_gives_up_safely()
    test_emergency_stops_the_booking_flow()
    test_hallucinated_reference_never_ships()
    test_writes_fail_closed_without_an_approver()
    print("\nAll agent-loop checks passed.")
