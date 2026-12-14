"""Domain registry.

Every capability the agent can route to is declared here once. The triage prompt and the
routing table are generated from this list, so adding a domain (Phase 5+) means
registering it here and providing its handler node, without touching the orchestrator.

`available=False` domains are known to the router so it can recognise the request and
answer honestly ("I can't do that yet"), instead of pretending to fetch data or book.
"""

from dataclasses import dataclass

REALTIME_TOOLS = (
    "get_current_time",
    "calculate",
    "get_weather",
    "get_exchange_rate",
    "search_news",
    "web_search",
    "read_wikipedia_article",
)

# Domains that cannot act yet (flights, hotels...) may still research: read-only tools.
RESEARCH_TOOLS = (
    "web_search",
    "read_wikipedia_article",
    "get_current_time",
    "calculate",
    "get_weather",
    "get_exchange_rate",
)

HEALTH_GUIDANCE = """Healthcare rules (you are not a doctor):
- EMERGENCY FIRST: if the message suggests an emergency (chest pain, trouble breathing,
  signs of stroke, severe bleeding, unconsciousness, severe allergic reaction, thoughts of
  self-harm, a serious injury), tell the user to call the local emergency number now (112
  in India) or go to the nearest emergency department, before anything else.
- To find the right place you need two things: WHERE the user is (area and city) and
  WHAT the problem is, in a few words. Ask only for what is missing, in one short message.
  Do not ask for more medical detail than needed to pick the kind of doctor.
- Suggest the kind of doctor that usually handles the problem (e.g. skin -> dermatologist,
  teeth -> dentist, child's fever -> paediatrician, joint or bone pain -> orthopaedist,
  eyes -> ophthalmologist, ear/nose/throat -> ENT, unclear or general -> general
  physician) and say it is a suggestion, not a diagnosis. Never diagnose or recommend
  medicines or doses.
- Then call find_healthcare with the location and specialty. Only mention places that
  appear in its results; say listings may be outdated and suggest calling ahead.
- Online appointment booking is not connected: give the phone number or website so the
  user can book directly. Never claim an appointment is booked."""


@dataclass(frozen=True)
class DomainSpec:
    name: str
    description: str
    examples: tuple[str, ...]
    available: bool
    # Registered tool names this domain's agent may call. WRITE/FINANCIAL tools only
    # create proposals. A domain with available=False becomes usable once one of its
    # own tools (tool.domain == name) is registered.
    tools: tuple[str, ...] = ()
    # Roadmap phase in which the real integration lands (for honest "not yet" answers).
    planned_phase: int | None = None
    # Extra instructions for the reply when the domain is available.
    guidance: str = ""


DOMAINS: tuple[DomainSpec, ...] = (
    DomainSpec(
        name="general",
        description=(
            "General conversation, explanations, writing, advice, planning help, "
            "calculations, the current date/time in any place, and any question that can be "
            "answered from general knowledge."
        ),
        examples=(
            "Explain how jet lag works",
            "Help me plan a 3-day Delhi itinerary",
            "What time is it in New York?",
            "Split 3480 rupees between 4 people with 10% tip",
        ),
        available=True,
        # Live-data tools are offered here too, so a misrouted question still gets real data.
        tools=REALTIME_TOOLS,
    ),
    DomainSpec(
        name="realtime_info",
        description=(
            "Questions that need current data: weather and forecasts, currency exchange "
            "rates, latest news. (Stock prices and flight status are not connected; the "
            "agent says so.)"
        ),
        examples=(
            "What's the weather in Chandigarh?",
            "USD to INR rate today",
            "Latest news about ISRO",
        ),
        available=True,
        tools=REALTIME_TOOLS,
    ),
    DomainSpec(
        name="restaurant_booking",
        description="Finding restaurants (by place, cuisine or name) and reserving a table.",
        examples=(
            "Book a table for two tomorrow evening in Chandigarh",
            "Good South Indian restaurants near Sector 17",
            "Is Pal Dhaba open now?",
        ),
        available=False,
        # The booking tool is not listed: it is never offered to the model. The workflow
        # proposes it from validated details (see orchestrator/booking.py).
        tools=("search_restaurants", "get_current_time", "calculate", "get_weather", "web_search"),
        planned_phase=7,
    ),
    DomainSpec(
        name="healthcare_appointment",
        description=(
            "Health problems that need a doctor, finding clinics, hospitals, doctors, "
            "dentists or pharmacies, and medical appointments."
        ),
        examples=(
            "Book a dermatologist appointment next week",
            "I have a bad toothache, which clinic should I go to?",
            "Hospitals near Sector 22 Chandigarh",
        ),
        available=False,
        tools=("find_healthcare", "web_search", "get_current_time"),
        guidance=HEALTH_GUIDANCE,
        planned_phase=9,
    ),
    DomainSpec(
        name="hotel_booking",
        description="Finding and booking hotels or other accommodation.",
        examples=("Find a hotel in Delhi for the weekend",),
        available=False,
        tools=RESEARCH_TOOLS,
        planned_phase=10,
    ),
    DomainSpec(
        name="travel_booking",
        description="Searching and booking flights, trains and other travel.",
        examples=("Book a flight from Delhi to Mumbai on Friday",),
        available=False,
        tools=RESEARCH_TOOLS,
        planned_phase=10,
    ),
    DomainSpec(
        name="other_action",
        description=(
            "Any other request to perform a real-world action the platform has no "
            "integration for (shopping orders, payments, emails, calendar changes)."
        ),
        examples=("Order me a phone charger", "Send an email to my landlord"),
        available=False,
        tools=RESEARCH_TOOLS,
    ),
)

DOMAINS_BY_NAME = {d.name: d for d in DOMAINS}


def get_domain(name: str) -> DomainSpec:
    return DOMAINS_BY_NAME.get(name, DOMAINS_BY_NAME["general"])
