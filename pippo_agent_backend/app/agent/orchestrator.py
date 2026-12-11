import re
from typing import Any

from langgraph.graph import END, StateGraph

from app.agent.state import AgentState
from app.llm.factory import create_llm_provider
from app.tools.registry import TOOLS


class PippoOrchestrator:
    def __init__(self) -> None:
        self.provider = create_llm_provider()
        self.graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(AgentState)
        graph.add_node("understand", self.understand)
        graph.add_node("execute", self.execute)
        graph.add_node("respond", self.respond)
        graph.set_entry_point("understand")
        graph.add_conditional_edges("understand", self.route, {"execute": "execute", "respond": "respond"})
        graph.add_edge("execute", "respond")
        graph.add_edge("respond", END)
        return graph.compile()

    def understand(self, state: AgentState) -> AgentState:
        decision = self.provider.decide(state["message"])

        if not decision.tool:
            numbers = re.findall(r"\d+(?:\.\d+)?", state["message"])
            operation = state["message"].lower()
            if len(numbers) >= 2 and ("multiply" in operation or "multiplied" in operation or "times" in operation or "*" in operation):
                decision.tool = "calculator"
                decision.intent = "calculator"
                decision.arguments = {"left": float(numbers[0]), "right": float(numbers[1])}
        return {
            "intent": decision.intent,
            "tool": decision.tool,
            "arguments": decision.arguments,
        }

    def route(self, state: AgentState) -> str:
        return "execute" if state.get("tool") in TOOLS else "respond"

    def execute(self, state: AgentState) -> AgentState:
        tool = TOOLS[state["tool"]]  # type: ignore[index]
        return {"tool_output": tool.execute(state.get("arguments", {}))}

    def respond(self, state: AgentState) -> AgentState:
        if state.get("tool_output") is not None:
            output = state["tool_output"]
            if "result" in output:
                result = output["result"]
                formatted = str(int(result)) if float(result).is_integer() else str(result)
                return {"response": f"The result is {formatted}."}
            if "utc" in output:
                return {"response": f"The current UTC time is {output['utc']}."}
        return {"response": "I understand. How can I help with food, email, or hotel planning?"}

    def run(self, message: str) -> dict[str, Any]:
        final = self.graph.invoke({"message": message})
        return {
            "intent": final.get("intent", "general"),
            "tool": final.get("tool"),
            "tool_output": final.get("tool_output"),
            "response": final.get("response", ""),
        }
