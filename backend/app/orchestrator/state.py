from __future__ import annotations

from operator import add
from typing import Annotated, Any, Awaitable, Callable, Required, TypedDict


class GraphState(TypedDict, total=False):
    run_id: Required[str]
    langsmith_trace_id: str
    query: Required[str]
    user: Required[dict[str, Any]]  # UserProfile serialized to dict

    query_plan: dict[str, Any]
    unavailable_sources: Annotated[list[str], add]
    wiki_chunks: list[dict]
    notion_chunks: list[dict]
    slack_chunks: list[dict]
    pdf_chunks: list[dict]
    context_chunks: list[dict]
    final_answer: dict[str, Any]

    emit: Required[Callable[[Any], Awaitable[None]]]
