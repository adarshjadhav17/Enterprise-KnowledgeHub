from pydantic import ValidationError

from app.agents.llm import ModelOutputError, call_llm_json
from app.config import get_settings
from app.models.model_outputs import QueryPlan
from app.models.schemas import TokenUsage
from app.security.guardrails import SOURCE_BY_SERVER


async def run_query_understanding(query: str) -> tuple[dict, TokenUsage, float, str]:
    if get_settings().llm_provider == "local":
        plan = QueryPlan(
            search_query=query, sources_to_search=list(SOURCE_BY_SERVER.values()),
            reasoning="Local demo · Searching all four sample sources using your original question.",
        )
        return plan.model_dump(), TokenUsage(), 0.0, "local"

    parsed, usage, latency_ms, model = await call_llm_json("query_understanding", query=query)
    try:
        plan = QueryPlan.model_validate(parsed)
    except ValidationError:
        raise ModelOutputError(usage, latency_ms, model) from None
    return plan.model_dump(), usage, latency_ms, model
