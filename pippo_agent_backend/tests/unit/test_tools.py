from app.tools.registry import CalculatorTool, UtcTimeTool


def test_calculator():
    assert CalculatorTool().execute({"left": 250, "right": 40})["result"] == 10000


def test_utc_time_is_structured():
    result = UtcTimeTool().execute({})
    assert "utc" in result
