import json
from typing import Protocol

from openai import OpenAI
from google import genai

from app.config import get_settings
from app.llm.structured_output import AgentDecision


class LLMProvider(Protocol):
    def decide(self, message: str) -> AgentDecision: ...


class OpenAIProvider:
    def __init__(self) -> None:
        settings = get_settings()
        self.client = OpenAI(api_key=settings.openai_api_key, timeout=settings.llm_timeout_seconds)
        self.model = settings.openai_model

    def decide(self, message: str) -> AgentDecision:
        response = self.client.responses.parse(
            model=self.model,
            input=[
                {"role": "system", "content": "Choose a tool only when needed. Return structured JSON."},
                {"role": "user", "content": message},
            ],
            text_format=AgentDecision,
        )
        if not response.output_parsed:
            raise RuntimeError("OpenAI returned no structured decision")
        return response.output_parsed


class GeminiProvider:
    def __init__(self) -> None:
        settings = get_settings()
        self.client = genai.Client(api_key=settings.gemini_api_key)
        self.model = settings.gemini_model

    def decide(self, message: str) -> AgentDecision:
        prompt = (
            "Choose a tool only when needed. Return JSON with intent, tool, arguments, and "
            f"final_answer_hint. User message: {json.dumps(message)}"
        )
        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config={"response_mime_type": "application/json"},
        )
        return AgentDecision.model_validate_json(response.text)


class LocalProvider:
    """Development fallback; keeps the demo usable when no API key is configured."""

    def decide(self, message: str) -> AgentDecision:
        lower = message.lower()
        if "utc" in lower or "current time" in lower:
            return AgentDecision(intent="utc_time", tool="utc_time")
        return AgentDecision(intent="general")


def create_llm_provider() -> LLMProvider:
    settings = get_settings()
    if settings.llm_provider.lower() == "gemini" and settings.gemini_api_key:
        return GeminiProvider()
    if settings.llm_provider.lower() == "openai" and settings.openai_api_key:
        return OpenAIProvider()
    return LocalProvider()
