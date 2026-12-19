"""Run query planning, parallel source searches, deterministic RBAC and synthesis.

Each parallel node returns its own state updates. Answer Journey replays the
local events, while LangSmith receives only the selected metrics.
"""
from __future__ import annotations

import time
import uuid

from langgraph.graph import StateGraph, START, END

from app.agents.llm import ModelOutputError
from app.agents.permission_agent import run_permission_check
from app.agents.query_agent import run_query_understanding
from app.agents.retrieval_agent import run_retrieval
from app.agents.synthesis_agent import Failure, SynthesisError, abstention, run_synthesis
from app.config import get_settings
from app.connectors.base import SourceUnavailable
from app.models.schemas import AgentName, EventType, GuardrailResult, RetrievalMetrics, TraceEvent, UserProfile
from app.observability.langsmith_metrics import trace_metrics
from app.observability.metrics import run_metrics, run_registry
from app.observability.retrieval import measure_retrieval, record_scores
from app.orchestrator.state import GraphState
from app.rag.query_cache import query_scope
from app.rag.ranking import rank_candidates, select_context
from app.security.guardrails import SOURCE_BY_SERVER, run_input_guardrails

SOURCE_NODE_MAP = {
    AgentName.WIKI.value: ("wiki_mcp", "wiki_chunks"),
    AgentName.NOTION.value: ("notion_mcp", "notion_chunks"),
    AgentName.SLACK.value: ("slack_mcp", "slack_chunks"),
    AgentName.PDF.value: ("sharepoint_mcp", "pdf_chunks"),
}


async def _emit(state: GraphState, event: TraceEvent) -> None:
    run_registry.add(state["run_id"], event)
    await state["emit"](event)


async def understand_query_node(state: GraphState) -> dict:
    await _emit(state, TraceEvent(
        event_type=EventType.RUN_STARTED, run_id=state["run_id"],
        message="Query Understanding Agent received the question.",
        payload={"langsmith_trace_id": state["langsmith_trace_id"]} if state.get("langsmith_trace_id") else {},
    ))

    guardrails = run_input_guardrails(state["query"])
    await _emit(state, TraceEvent(
        event_type=EventType.GUARDRAIL_CHECK, run_id=state["run_id"],
        agent=AgentName.QUERY_UNDERSTANDING, guardrails=guardrails,
        message="Input guardrails evaluated.",
    ))

    await _emit(state, TraceEvent(
        event_type=EventType.AGENT_STARTED, run_id=state["run_id"],
        agent=AgentName.QUERY_UNDERSTANDING, skill="query_understanding",
        message="Cleaning the English query and choosing sources...",
    ))

    with trace_metrics("Query Understanding") as metrics:
        metrics["input_checks_flagged"] = sum(not check.passed for check in guardrails)
        try:
            parsed, usage, latency_ms, model = await run_query_understanding(state["query"])
        except ModelOutputError as exc:
            metrics.update(validated=False, tokens=exc.usage.total_tokens, cost_usd=exc.usage.cost_usd,
                           input_tokens=exc.usage.input_tokens, output_tokens=exc.usage.output_tokens)
            await _emit(state, TraceEvent(
                event_type=EventType.GUARDRAIL_CHECK, run_id=state["run_id"],
                agent=AgentName.QUERY_UNDERSTANDING, latency_ms=exc.latency_ms,
                token_usage=exc.usage, model=exc.model, message="Invalid search plan. Retrieval stopped.",
                guardrails=[GuardrailResult(check_name="query_plan_validation", passed=False,
                                            detail="The model returned an invalid search plan.")],
            ))
            raise
        metrics["validated"] = True
        metrics.update(tokens=usage.total_tokens, cost_usd=usage.cost_usd,
                       input_tokens=usage.input_tokens, output_tokens=usage.output_tokens)

    await _emit(state, TraceEvent(
        event_type=EventType.QUERY_UNDERSTOOD, run_id=state["run_id"],
        agent=AgentName.QUERY_UNDERSTANDING, latency_ms=latency_ms, token_usage=usage,
        model=model, skill="query_understanding",
        guardrails=[GuardrailResult(check_name="query_plan_validation", passed=True,
                                    detail="Search plan matched the query schema.")],
        message=parsed.get("reasoning", "Query understood."), payload=parsed,
    ))
    return {"query_plan": parsed}


def _make_source_node(node_key: str):
    server, state_key = SOURCE_NODE_MAP[node_key]
    agent_enum = AgentName(node_key)
    source_label = SOURCE_BY_SERVER[server]

    async def node(state: GraphState) -> dict:
        plan = state.get("query_plan", {})
        sources = plan.get("sources_to_search", SOURCE_BY_SERVER.values())
        search_query = plan.get("search_query", state["query"])

        if source_label not in sources:
            with trace_metrics(node_key) as metrics:
                metrics.update(skipped=True, chunks=0, tool_calls=0, cost_usd=0.0)
            await _emit(state, TraceEvent(
                event_type=EventType.AGENT_COMPLETED, run_id=state["run_id"],
                agent=agent_enum, message="Skipped — not relevant to this query.",
                payload={"skipped": True},
            ))
            return {state_key: []}

        await _emit(state, TraceEvent(
            event_type=EventType.AGENT_MESSAGE, run_id=state["run_id"],
            from_agent=AgentName.QUERY_UNDERSTANDING, to_agent=agent_enum,
            message=f"Coordinator dispatches: search {source_label} for relevant chunks.",
        ))
        await _emit(state, TraceEvent(
            event_type=EventType.AGENT_STARTED, run_id=state["run_id"], agent=agent_enum,
        ))

        top_k = get_settings().top_k_per_source
        stats = RetrievalMetrics()
        try:
            with trace_metrics(node_key) as metrics, measure_retrieval(stats):
                try:
                    results, tool_calls = await run_retrieval(server, search_query, top_k)
                    record_scores(stats, results)
                    metrics.update(chunks=len(results), tool_calls=len(tool_calls), skipped=False)
                finally:
                    metrics.update(stats.model_dump(exclude_none=True))
                    metrics["cost_usd"] = stats.embedding_cost_usd
        except SourceUnavailable:
            await _emit(state, TraceEvent(
                event_type=EventType.AGENT_COMPLETED, run_id=state["run_id"], agent=agent_enum,
                message=f"{source_label} is unavailable. Search results may be incomplete.",
                payload={"unavailable": True, "chunk_count": 0}, retrieval=stats,
            ))
            return {state_key: [], "unavailable_sources": [source_label]}
        except Exception:
            await _emit(state, TraceEvent(
                event_type=EventType.AGENT_COMPLETED, run_id=state["run_id"], agent=agent_enum,
                message=f"{source_label} search failed.", payload={"failed": True}, retrieval=stats,
            ))
            raise

        for tc in tool_calls:
            await _emit(state, TraceEvent(
                event_type=EventType.AGENT_TOOL_CALL, run_id=state["run_id"], agent=agent_enum,
                tool_calls=[tc], latency_ms=tc.latency_ms, message=f"Called {tc.mcp_server}.search",
            ))

        await _emit(state, TraceEvent(
            event_type=EventType.AGENT_COMPLETED, run_id=state["run_id"], agent=agent_enum,
            message=f"Found {len(results)} candidate chunk(s).",
            payload={"chunk_count": len(results)}, retrieval=stats,
        ))
        return {state_key: results}

    return node


async def permission_node(state: GraphState) -> dict:
    all_chunks = [
        chunk for _, state_key in SOURCE_NODE_MAP.values()
        for chunk in state.get(state_key, [])
    ]
    unavailable = state.get("unavailable_sources", [])
    sources = state.get("query_plan", {}).get("sources_to_search", SOURCE_BY_SERVER.values())
    if unavailable and all(source in unavailable for source in sources):
        raise SourceUnavailable("All selected knowledge sources are unavailable. Please retry.")

    for node_key, (server, _) in SOURCE_NODE_MAP.items():
        label = SOURCE_BY_SERVER[server]
        agent_enum = AgentName(node_key)
        if label not in sources or label in unavailable:
            continue
        await _emit(state, TraceEvent(
            event_type=EventType.AGENT_MESSAGE, run_id=state["run_id"],
            from_agent=agent_enum, to_agent=AgentName.PERMISSION,
            message="Candidate chunks handed to Permission Agent.",
        ))

    await _emit(state, TraceEvent(
        event_type=EventType.AGENT_STARTED, run_id=state["run_id"],
        agent=AgentName.PERMISSION, skill="permission_agent",
        message=f"Evaluating access for {len(all_chunks)} candidate chunk(s)...",
    ))

    user = UserProfile.model_validate(state["user"])
    with trace_metrics("Permission") as metrics:
        annotated = rank_candidates(run_permission_check(user, all_chunks))
        context = select_context(annotated)
        positions = {chunk["chunk_id"]: i for i, chunk in enumerate(context, 1)}
        allowed_count = sum(c["allowed"] for c in annotated)
        denied_count = len(annotated) - allowed_count
        metrics.update(allowed=allowed_count, denied=denied_count, context_chunks=len(context),
                       outside_context=allowed_count - len(context), cost_usd=0.0)

    for rank, c in enumerate(annotated, 1):
        allowed = c["allowed"]
        message = f"ALLOWED: {c['title']}" if allowed else f"DENIED: {c['title']} — {c['denial_reason']}"
        await _emit(state, TraceEvent(
            event_type=EventType.ACCESS_DECISION, run_id=state["run_id"],
            agent=AgentName.PERMISSION, message=message,
            payload={
                "chunk_id": c["chunk_id"], "title": c["title"], "allowed": allowed,
                "source": c["source"], "url": c["url"], "department": c["department"],
                "sensitivity": c["sensitivity"], "snippet": c["text"][:180],
                "denial_reason": c.get("denial_reason"), "score": c.get("score"),
                "retrieval_method": c.get("retrieval_method", "connector"),
                "rank": rank, "context_position": positions.get(c["chunk_id"]),
            },
        ))

    await _emit(state, TraceEvent(
        event_type=EventType.AGENT_COMPLETED, run_id=state["run_id"], agent=AgentName.PERMISSION,
        message=f"{allowed_count} chunk(s) allowed, {denied_count} denied, {len(context)} selected.",
    ))
    return {"context_chunks": context}


async def synthesis_node(state: GraphState) -> dict:
    await _emit(state, TraceEvent(
        event_type=EventType.AGENT_MESSAGE, run_id=state["run_id"],
        from_agent=AgentName.PERMISSION, to_agent=AgentName.SYNTHESIS,
        message="Permitted chunks handed to Synthesis Agent.",
    ))
    await _emit(state, TraceEvent(
        event_type=EventType.SYNTHESIS_STARTED, run_id=state["run_id"],
        agent=AgentName.SYNTHESIS, skill="synthesis",
        message="Writing the final cited answer...",
    ))

    citations_valid = True
    claims_valid: bool | None = None

    partial = False

    async def report_retry(reason: Failure, detail: str) -> None:
        metrics["retry_count"] = 1
        metrics[f"retry_due_to_{reason.name.lower()}"] = True
        await _emit(state, TraceEvent(
            event_type=EventType.GUARDRAIL_CHECK, run_id=state["run_id"],
            agent=AgentName.SYNTHESIS, message="Retrying once with the same permitted sources.",
            guardrails=[GuardrailResult(
                check_name="synthesis_first_attempt", passed=False, detail=detail,
            )],
        ))

    with trace_metrics("Synthesis") as metrics:
        metrics["retry_count"] = 0
        try:
            parsed, usage, latency_ms, model = await run_synthesis(
                state["query"], state.get("context_chunks", []), on_retry=report_retry,
            )
        except SynthesisError as exc:
            usage, latency_ms, model = exc.usage, exc.latency_ms, exc.model
            parsed = abstention()
            parsed["answer"] = "I found sources, but couldn’t verify the answer after two attempts. Please retry."
            valid = False
            detail = exc.detail
            partial = exc.partial is not None
            if exc.partial is not None:
                parsed = exc.partial
            metrics[f"failed_due_to_{exc.reason.name.lower()}"] = True
            if exc.reason is Failure.CLAIM:
                claims_valid = False
                claim_detail = exc.detail
                detail = "Citations matched the selected sources."
            else:
                citations_valid = False
            if exc.reason is Failure.PROVIDER:
                parsed["answer"] = "The verification retry could not reach the model. Please try again."
        else:
            valid = True
            if parsed.get("citation_chunk_ids"):
                claims_valid = True
            detail = (
                "Inline numbers, exact IDs and evidence excerpts matched the selected sources."
                if parsed.get("citation_chunk_ids") else "Insufficient evidence. No factual answer issued."
            )
        metrics["retry_recovered"] = bool(metrics["retry_count"] and valid and parsed.get("citation_chunk_ids"))
        if claims_valid is not None:
            metrics["claims_consistent"] = claims_valid
        metrics.update(tokens=usage.total_tokens, cost_usd=usage.cost_usd,
                       input_tokens=usage.input_tokens, output_tokens=usage.output_tokens,
                       citations_valid=citations_valid, withheld=not valid and not partial, partial=partial,
                       validated=valid, citations=len(parsed.get("citation_chunk_ids", [])))

    checks = [GuardrailResult(
        check_name="citation_grounding_check", passed=citations_valid, detail=detail,
    )]
    if claims_valid is not None:
        checks.append(GuardrailResult(
            check_name="claim_consistency", passed=claims_valid,
            detail=("Local quantity, date and negation checks passed." if claims_valid
                    else claim_detail),
        ))
    if partial:
        completion_message = "Partial answer. Unverified sections withheld."
    elif not valid:
        completion_message = "Unverified answer withheld."
    elif not parsed.get("citation_chunk_ids"):
        completion_message = "Insufficient permitted information to answer."
    elif metrics["retry_recovered"]:
        completion_message = "Answer verified on the second attempt."
    else:
        completion_message = "Final answer ready."
    await _emit(state, TraceEvent(
        event_type=EventType.RUN_COMPLETED, run_id=state["run_id"], agent=AgentName.SYNTHESIS,
        latency_ms=latency_ms, token_usage=usage, model=model, skill="synthesis",
        guardrails=checks, payload=parsed,
        message=completion_message,
    ))
    return {"final_answer": parsed}


def build_graph():
    graph = StateGraph(GraphState)
    graph.add_node("understand_query", understand_query_node)
    for node_key in SOURCE_NODE_MAP:
        graph.add_node(node_key, _make_source_node(node_key))
    graph.add_node("permission_agent", permission_node)
    graph.add_node("synthesis_agent", synthesis_node)

    graph.add_edge(START, "understand_query")
    for node_key in SOURCE_NODE_MAP:
        graph.add_edge("understand_query", node_key)
        graph.add_edge(node_key, "permission_agent")
    graph.add_edge("permission_agent", "synthesis_agent")
    graph.add_edge("synthesis_agent", END)

    return graph.compile()


compiled_graph = build_graph()


async def run_orchestration(query: str, user: dict, emit) -> tuple[str, dict]:
    trace_id = uuid.uuid4()
    run_id = f"run-{trace_id.hex[:12]}"
    run_registry.start(run_id)

    initial_state: GraphState = {
        "run_id": run_id, "query": query, "user": user, "emit": emit,
    }

    settings = get_settings()
    if settings.langsmith_metrics_enabled and settings.langsmith_api_key.get_secret_value().strip():
        initial_state["langsmith_trace_id"] = str(trace_id)
    try:
        with query_scope(), trace_metrics("Knowledge search", root=True, root_id=trace_id) as metrics:
            start = time.perf_counter()
            try:
                final_state = dict(await compiled_graph.ainvoke(initial_state))
            finally:
                wall_clock_ms = (time.perf_counter() - start) * 1000
                events = run_registry.get(run_id)
                totals = run_metrics(events)
                metrics.update(totals, duration_ms=wall_clock_ms)
    finally:
        run_registry.finish(run_id)

    final_state["wall_clock_ms"] = wall_clock_ms
    final_state["total_latency_ms"] = sum(e.latency_ms or 0.0 for e in events)
    final_state["total_tokens"] = totals["tokens"]
    final_state["total_cost_usd"] = totals["total_cost_usd"]
    return run_id, final_state
