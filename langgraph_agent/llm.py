"""Shared LLM client: boto3 Bedrock Converse API via the local floci emulator.

boto3 -> http://localhost:4566 (floci, see docker-compose.yml) -> OpenRouter model.
"""

from __future__ import annotations

import os
from typing import Any

import boto3
from botocore.config import Config

ENDPOINT_URL = os.environ.get("BEDROCK_ENDPOINT_URL", "http://localhost:4566")
MODEL_ID = os.environ.get("AGENT_MODEL", "nvidia/nemotron-3.5-super-vl:free")
MAX_TOKENS = 4096

bedrock = boto3.client(
    "bedrock-runtime",
    endpoint_url=ENDPOINT_URL,
    region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
    aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID", "test"),  # floci accepts dummy creds
    aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY", "test"),
    # floci's proxy timeout is 110s; wait a bit longer and don't silently re-send.
    config=Config(read_timeout=120, retries={"max_attempts": 1}),
)


def converse(system: str, messages: list[dict], tool_config: dict | None = None,
             max_tokens: int = MAX_TOKENS) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "modelId": MODEL_ID,
        "system": [{"text": system}],
        "messages": messages,
        "inferenceConfig": {"maxTokens": max_tokens},
    }
    if tool_config:
        kwargs["toolConfig"] = tool_config
    return bedrock.converse(**kwargs)


def tool_spec(name: str, description: str, properties: dict, required: list[str]) -> dict:
    """Build a Converse API toolSpec entry."""
    return {
        "toolSpec": {
            "name": name,
            "description": description,
            "inputSchema": {"json": {"type": "object", "properties": properties, "required": required}},
        }
    }
