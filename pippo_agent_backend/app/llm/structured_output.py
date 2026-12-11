from pydantic import BaseModel, Field


class AgentDecision(BaseModel):
    intent: str = Field(description="general, calculator, utc_time, food, email, or hotel")
    tool: str | None = Field(default=None, description="Tool name when a tool is required")
    arguments: dict = Field(default_factory=dict)
    final_answer_hint: str = Field(default="", description="Optional direct answer hint")
