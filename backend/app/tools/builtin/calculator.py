"""Real tool: exact arithmetic, so the model never does mental math on money or quantities.

Evaluates a restricted AST (numbers and arithmetic operators only). There is no `eval`,
no names, no attribute access, no function calls, and exponent/size limits prevent
resource exhaustion."""

import ast
import operator
from decimal import Decimal, DivisionByZero, InvalidOperation, getcontext
from typing import Any

from pydantic import BaseModel, Field

from app.tools.base import Tool, ToolContext, ToolError

_MAX_EXPR = 200
_MAX_EXPONENT = 100
_MAX_MAGNITUDE = Decimal(10) ** 30

_BINARY: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY: dict[type[ast.unaryop], Any] = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def evaluate(expression: str) -> Decimal:
    if len(expression) > _MAX_EXPR:
        raise ToolError("expression_too_long", f"Expressions are limited to {_MAX_EXPR} chars.")
    expr = (
        expression.replace("\u00d7", "*").replace("\u00f7", "/").replace("^", "**").replace(",", "")
    )
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise ToolError("invalid_expression", "Not a valid arithmetic expression.") from exc

    getcontext().prec = 34

    def walk(node: ast.AST) -> Decimal:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return Decimal(str(node.value))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
            return _UNARY[type(node.op)](walk(node.operand))  # type: ignore[no-any-return]
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            left, right = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Pow) and (
                abs(right) > _MAX_EXPONENT or right != right.to_integral_value()
            ):
                raise ToolError("unsupported", "Only whole exponents up to 100 are supported.")
            result: Decimal = _BINARY[type(node.op)](left, right)
            if abs(result) > _MAX_MAGNITUDE:
                raise ToolError("too_large", "Result is too large.")
            return result
        raise ToolError("invalid_expression", "Only numbers and + - * / // % ** ( ) are allowed.")

    try:
        return walk(tree)
    except (DivisionByZero, ZeroDivisionError) as exc:
        raise ToolError("division_by_zero", "Division by zero.") from exc
    except InvalidOperation as exc:
        raise ToolError("invalid_expression", "The expression could not be evaluated.") from exc


class CalculateInput(BaseModel):
    expression: str = Field(
        description=(
            "Arithmetic expression, e.g. '(1499 * 3) * 1.18'. Numbers and + - * / // % ** ( ) only."
        ),
        min_length=1,
        max_length=_MAX_EXPR,
    )


class CalculateOutput(BaseModel):
    expression: str
    result: str


class CalculatorTool(Tool[CalculateInput, CalculateOutput]):
    name = "calculate"
    description = (
        "Evaluate an arithmetic expression exactly. Use it for any non-trivial math "
        "(totals, splits, percentages, unit arithmetic) instead of calculating mentally."
    )
    domain = "general"
    input_model = CalculateInput
    output_model = CalculateOutput
    activity_label = "Calculating"
    source = "Built-in calculator"
    timeout_seconds = 2.0
    max_attempts = 1

    async def run(self, args: CalculateInput, ctx: ToolContext) -> CalculateOutput:
        value = evaluate(args.expression)
        text = format(value.normalize(), "f") if value == value.to_integral_value() else str(value)
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return CalculateOutput(expression=args.expression, result=text)
