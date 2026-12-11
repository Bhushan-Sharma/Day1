from app.agent.orchestrator import PippoOrchestrator


def test_calculator_request():
    result = PippoOrchestrator().run("Calculate 250 multiplied by 40.")
    assert result["tool"] == "calculator"
    assert result["tool_output"]["result"] == 10000


def test_general_request():
    result = PippoOrchestrator().run("Hello, Pippo")
    assert result["tool"] is None
    assert result["response"]
