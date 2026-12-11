from datetime import datetime, timezone
from typing import Any

from app.tools.base import BaseTool


class CalculatorTool(BaseTool):
    name = "calculator"
    description = "Multiply two numbers"

    def execute(self, arguments: dict[str, Any]) -> dict[str, Any]:
        left = float(arguments["left"])
        right = float(arguments["right"])
        result = left * right
        return {"result": result}


class UtcTimeTool(BaseTool):
    name = "utc_time"
    description = "Get the current UTC time"

    def execute(self, arguments: dict[str, Any]) -> dict[str, Any]:
        del arguments
        return {"utc": datetime.now(timezone.utc).isoformat()}


TOOLS: dict[str, BaseTool] = {
    "calculator": CalculatorTool(),
    "utc_time": UtcTimeTool(),
}
