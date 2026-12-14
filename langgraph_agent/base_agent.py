"""Reusable tool-calling agent:  START -> agent --(tool calls?)--> tools -> agent ... -> END"""

from __future__ import annotations

from typing import Annotated, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from llm import converse

MAX_STEPS = 15  # safety cap on agent<->tools round trips per user turn


def append_messages(left: list[dict], right: list[dict]) -> list[dict]:
    """Reducer: nodes return new messages, LangGraph appends them to history."""
    return left + right


class AgentState(TypedDict, total=False):
    messages: Annotated[list[dict], append_messages]  # Bedrock Converse format
    stop_reason: str
    steps: int
    route: str  # which specialist agent handled the turn (set by the router)


def make_agent(system_prompt: str, tool_specs: list[dict], tool_funcs: dict[str, Callable[..., str]]):
    tool_config = {"tools": tool_specs}

    def agent_node(state: AgentState) -> dict:
        response = converse(system_prompt, state["messages"], tool_config)
        message = response["output"]["message"]
        return {
            "messages": [{"role": "assistant", "content": message.get("content", [])}],
            "stop_reason": response.get("stopReason", "end_turn"),
            "steps": state.get("steps", 0) + 1,
        }

    def tools_node(state: AgentState) -> dict:
        results = []
        for block in state["messages"][-1]["content"]:
            call = block.get("toolUse")
            if not call:
                continue
            func = tool_funcs.get(call["name"])
            try:
                if func is None:
                    raise ValueError(f"Unknown tool: {call['name']}")
                output, status = func(**(call.get("input") or {})), "success"
            except Exception as exc:  # report the failure to the model instead of crashing
                output, status = f"Error: {exc}", "error"
            results.append(
                {"toolResult": {"toolUseId": call["toolUseId"], "content": [{"text": output}], "status": status}}
            )
        # All results go back in ONE user message.
        return {"messages": [{"role": "user", "content": results}]}

    def route_after_agent(state: AgentState) -> str:
        if state["steps"] >= MAX_STEPS:
            return END
        # Some proxied models report end_turn even when they emit tool calls, so check both.
        has_calls = any("toolUse" in b for b in state["messages"][-1]["content"])
        return "tools" if state["stop_reason"] == "tool_use" or has_calls else END

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tools_node)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route_after_agent, ["tools", END])
    graph.add_edge("tools", "agent")
    return graph.compile()
