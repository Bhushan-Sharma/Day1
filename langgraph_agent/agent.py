"""Multi-agent app: a router sends each question to the right specialist agent.

    START -> router --> pdf_agent      (Q&A over the PDFs in the stack/ folder)
                    --> weather_agent  (Open-Meteo weather)
                    --> general_agent  (calculator, clock, notes)  -> END

Every agent shares one conversation history, kept per thread by the checkpointer.
LLM calls go through floci (see docker-compose.yml and llm.py).
"""

from __future__ import annotations

import re

from botocore.exceptions import BotoCoreError, ClientError
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

import general_tools
import pdf_tools
import weather_tools
from base_agent import AgentState, make_agent
from llm import ENDPOINT_URL, MODEL_ID, converse

AGENTS = {
    "pdf": make_agent(pdf_tools.SYSTEM_PROMPT, pdf_tools.TOOL_SPECS, pdf_tools.TOOL_FUNCS),
    "weather": make_agent(weather_tools.SYSTEM_PROMPT, weather_tools.TOOL_SPECS, weather_tools.TOOL_FUNCS),
    "general": make_agent(general_tools.SYSTEM_PROMPT, general_tools.TOOL_SPECS, general_tools.TOOL_FUNCS),
}

ROUTER_PROMPT = (
    "You route a user's message to one assistant. Reply with exactly one word:\n"
    "pdf     - questions about the user's documents: BHEL / ET / ST exam pattern, syllabus, "
    "recruitment advertisement, eligibility, FAQs, the ORION platform proposal, or 'my PDFs/documents'\n"
    "weather - weather, temperature, rain, forecast for a place\n"
    "general - anything else (maths, time, notes, chit-chat)\n"
    "Use the recent conversation to resolve follow-ups like 'and tomorrow?'."
)


def _text_of(message: dict) -> str:
    return " ".join(b["text"] for b in message["content"] if "text" in b).strip()


def router_node(state: AgentState) -> dict:
    # Give the router the last few text turns only (no tool blocks) - cheap and enough for follow-ups.
    recent = [m for m in state["messages"] if _text_of(m)][-5:]
    transcript = "\n".join(f"{m['role']}: {_text_of(m)[:500]}" for m in recent)
    try:
        resp = converse(ROUTER_PROMPT, [{"role": "user", "content": [{"text": transcript}]}], max_tokens=1000)
        answer = _text_of(resp["output"]["message"]).lower()
    except (ClientError, BotoCoreError):
        answer = ""
    match = re.search(r"\b(pdf|weather|general)\b", answer)
    return {"route": match.group(1) if match else "general"}


def _specialist(name: str):
    agent = AGENTS[name]

    def run(state: AgentState) -> dict:
        before = len(state["messages"])
        out = agent.invoke({"messages": state["messages"], "steps": 0})
        # Return only the new messages; the parent reducer appends them to history.
        return {"messages": out["messages"][before:], "stop_reason": out["stop_reason"]}

    return run


def build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("router", router_node)
    for name in AGENTS:
        graph.add_node(f"{name}_agent", _specialist(name))
        graph.add_edge(f"{name}_agent", END)
    graph.add_edge(START, "router")
    graph.add_conditional_edges("router", lambda s: f"{s['route']}_agent",
                                [f"{n}_agent" for n in AGENTS])
    return graph.compile(checkpointer=InMemorySaver())


def final_text(state: AgentState) -> str:
    text = _text_of(state["messages"][-1])
    if state.get("stop_reason") == "max_tokens":
        text += "\n[Response truncated: hit max tokens]"
    return text or "[no text response]"


def main() -> None:
    app = build_graph()
    config = {"configurable": {"thread_id": "cli-session"}}
    print(f"Multi-agent assistant ({MODEL_ID} via {ENDPOINT_URL})")
    print(f"PDF folder: {pdf_tools.PDF_DIR}")
    print("Ask about your PDFs, the weather, or anything else. Type 'exit' to quit.\n")
    while True:
        try:
            user_input = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if user_input.lower() in {"exit", "quit"}:
            break
        if not user_input:
            continue
        try:
            state = app.invoke({"messages": [{"role": "user", "content": [{"text": user_input}]}]}, config)
        except ClientError as e:
            print(f"Bedrock error: {e.response['Error'].get('Message', e)}")
            continue
        except BotoCoreError as e:
            print(f"Connection error ({e}). Is floci running? Try: docker compose up -d")
            continue
        print(f"\n[{state['route']} agent] {final_text(state)}\n")


if __name__ == "__main__":
    main()
