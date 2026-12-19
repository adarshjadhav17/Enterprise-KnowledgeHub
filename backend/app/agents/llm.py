"""
Shared LLM invocation helper. Every agent goes through this single function
so that skill-file loading, provider selection, JSON parsing, latency
measurement, and token accounting are implemented once.

ChatOpenAI provides the OpenAI model client.
"""
from __future__ import annotations

import json
import re
import time
from functools import lru_cache
from pathlib import Path

from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from app.config import get_settings
from app.models.schemas import TokenUsage
from app.observability.metrics import compute_cost

settings = get_settings()
SKILLS_DIR = Path(__file__).resolve().parent.parent / "skills"


@lru_cache(maxsize=1)
def _get_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.openai_chat_model,
        api_key=SecretStr(settings.openai_api_key),
        temperature=0.2,
    )


def load_skill(skill_name: str, **variables: str) -> str:
    """Load a skill file from /app/skills and fill in {variables}."""
    path = SKILLS_DIR / f"{skill_name}.skill.md"
    raw = path.read_text(encoding="utf-8")
    body = re.sub(r"^---.*?---\s*", "", raw, flags=re.DOTALL)
    try:
        return body.format(**variables)
    except KeyError as exc:
        raise ValueError(f"Missing variable {exc} for skill '{skill_name}'") from exc


class ModelOutputError(ValueError):
    """Keep usage for failed calls without exposing provider output."""

    def __init__(self, usage: TokenUsage, latency_ms: float, model: str):
        super().__init__("The model response failed validation. Please retry.")
        self.usage = usage
        self.latency_ms = latency_ms
        self.model = model


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def extract_json(text: str) -> dict:
    try:
        result = json.loads(text, object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError):
        raise ValueError("Invalid JSON response") from None
    if not isinstance(result, dict):
        raise ValueError("Expected a JSON object")
    return result


async def call_llm_json(skill_name: str, **variables: str) -> tuple[dict, TokenUsage, float, str]:
    """
    Loads a skill file, calls the active LLM provider, parses the JSON response.
    Returns: (parsed_json, token_usage, latency_ms, model_name)
    """
    prompt = load_skill(skill_name, **variables)
    llm = _get_llm()
    model_name = settings.openai_chat_model

    start = time.perf_counter()
    response = await llm.ainvoke(prompt, response_format={"type": "json_object"})
    latency_ms = (time.perf_counter() - start) * 1000

    usage_meta = getattr(response, "usage_metadata", None) or {}
    input_tokens = usage_meta.get("input_tokens", 0)
    output_tokens = usage_meta.get("output_tokens", 0)
    token_usage = TokenUsage(
        input_tokens=input_tokens, output_tokens=output_tokens,
        total_tokens=input_tokens + output_tokens,
        cost_usd=compute_cost(input_tokens, output_tokens),
    )

    content = response.content
    if not isinstance(content, str):
        raise ModelOutputError(token_usage, latency_ms, model_name)
    try:
        parsed = extract_json(content)
    except ValueError:
        raise ModelOutputError(token_usage, latency_ms, model_name) from None
    return parsed, token_usage, latency_ms, model_name
