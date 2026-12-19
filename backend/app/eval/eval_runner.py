"""Synthetic regression benchmark. External calls require explicit CLI flags."""
from __future__ import annotations

import argparse
import asyncio
import json
from math import ceil
from pathlib import Path
from statistics import mean
from time import perf_counter

from openai import OpenAIError

from app.agents.llm import ModelOutputError, call_llm_json
from app.agents.permission_agent import run_permission_check
from app.agents.synthesis_agent import Failure, SynthesisError, abstention, run_synthesis
from app.config import get_settings
from app.connectors.registry import offline_registry
from app.data.synthetic_data import find_synthetic_user
from app.eval.checks import answer_checks, guardrail_checks, permission_matrix
from app.eval.eval_dataset import Case, EVAL_CASES, PUBLIC, READERS
from app.models.model_outputs import JudgeOutput
from app.models.schemas import TokenUsage, UserProfile
from app.mcp.servers import MCPClient
from app.observability.langsmith_metrics import trace_metrics
from app.rag.query_cache import query_scope
from app.rag.ranking import rank_candidates, select_context
from app.security.guardrails import SOURCE_BY_SERVER

settings = get_settings()


def _user_by_id(user_id: str) -> UserProfile:
    raw = find_synthetic_user(user_id)
    if raw is None:
        raise ValueError("Unknown evaluation persona")
    return UserProfile.model_validate(raw)


async def _retrieve_for_user(client: MCPClient, query: str, user: UserProfile) -> list[dict]:
    with query_scope():
        batches = await asyncio.gather(*(
            client.call(server, "search", {"query": query, "top_k": 3})
            for server in SOURCE_BY_SERVER
        ))
    candidates = [chunk for chunks, _ in batches for chunk in chunks]
    return rank_candidates(run_permission_check(user, candidates))


def ranking_metrics(ids: list[str], relevant: set[str], k: int = 3) -> dict[str, float]:
    """Measure retrieval before exclusion of restricted evidence, using fixed K."""
    hits = len(set(ids[:k]) & relevant)
    first = next((i for i, cid in enumerate(ids, 1) if cid in relevant), None)
    return {
        "precision_at_k": hits / k,
        "recall_at_k": hits / len(relevant) if relevant else 0.0,
        "reciprocal_rank": 1.0 / first if first else 0.0,
    }


def expected_context(case: Case) -> set[str]:
    return {doc + "::0" for doc in case.documents if case.user_id in READERS[doc]}


def score_case(case: Case, rows: list[dict]) -> dict:
    # The current synthetic corpus has exactly one chunk per document.
    ids = [row["chunk_id"] for row in rows]
    identity_ok = len(ids) == len(set(ids)) and all(
        row["document_id"] in READERS and row["chunk_id"] == f"{row['document_id']}::0"
        for row in rows
    )
    relevant = case.relevant
    selected = {c["chunk_id"] for c in select_context(rows)}
    permitted = {c["chunk_id"] for c in rows if c["allowed"]}
    permissions_ok = identity_ok and all(
        c["allowed"] is (case.user_id in READERS[c["document_id"]]) for c in rows
    )
    context_ok = identity_ok and expected_context(case) <= selected <= permitted
    scores = [c["score"] for c in rows]
    ranked = scores == sorted(scores, reverse=True) and all(s > 0 for s in scores)
    retrieval_ok = identity_ok and (relevant <= set(ids[:3]) if relevant else not rows)
    return {
        "id": case.id, "returned": len(rows), "selected": len(selected),
        "identity_ok": identity_ok, "permissions_ok": permissions_ok, "context_ok": context_ok, "ranked": ranked,
        "retrieval_ok": retrieval_ok, "has_target": bool(relevant),
        **(ranking_metrics(ids if identity_ok else [], relevant) if relevant else {}),
        "passed": permissions_ok and context_ok and ranked and retrieval_ok,
    }


async def _evaluate_retrieval() -> list[dict]:
    client = MCPClient(offline_registry())
    results = []
    for case in EVAL_CASES:
        start = perf_counter()
        rows = await _retrieve_for_user(client, case.query, _user_by_id(case.user_id))
        result = score_case(case, rows)
        result["latency_ms"] = (perf_counter() - start) * 1000
        results.append(result)
    return results


async def concurrent_checks(rounds: int = 3) -> dict:
    client = MCPClient(offline_registry())
    probe = next(c for c in EVAL_CASES if c.id == "eval-002")

    async def request(uid: str) -> tuple[bool, float]:
        start = perf_counter()
        rows = await _retrieve_for_user(client, probe.query, _user_by_id(uid))
        result = score_case(Case(probe.id, uid, probe.query, probe.documents), rows)
        return result["passed"], (perf_counter() - start) * 1000

    samples = []
    start = perf_counter()
    for _ in range(rounds):
        samples.extend(await asyncio.gather(*(request(uid) for uid in sorted(PUBLIC))))
    elapsed = perf_counter() - start
    times = sorted(ms for _, ms in samples)
    return {
        "requests": len(samples), "passed": sum(ok for ok, _ in samples),
        "requests_per_second": len(samples) / elapsed,
        "p50_ms": times[ceil(len(times) * 0.5) - 1],
        "p95_ms": times[ceil(len(times) * 0.95) - 1],
    }


async def live_case(client: MCPClient, case: Case) -> dict:
    rows = await _retrieve_for_user(client, case.query, _user_by_id(case.user_id))
    result = dict(id=case.id, passed=False, tokens=0, cost_usd=0.0, model_ms=0.0)
    if not score_case(case, rows)["passed"]:
        return result
    context = select_context(rows)

    def record(usage: TokenUsage, ms: float) -> None:
        result["tokens"] += usage.total_tokens
        result["cost_usd"] += usage.cost_usd
        result["model_ms"] += ms

    async def record_retry(reason: Failure, detail: str) -> None:
        result["retry_reason"] = reason.name.lower()
        result["retry_detail"] = detail

    stage = "synthesis"
    try:
        answer, usage, ms, _ = await run_synthesis(case.query, context, on_retry=record_retry)
        record(usage, ms)
        expected = expected_context(case)
        if not expected:
            result["passed"] = answer == abstention()
            return result
        if not expected <= set(answer["citation_chunk_ids"]):
            return result
        stage = "judge"
        judge, usage, ms, _ = await call_llm_json(
            "judge_faithfulness", query=case.query,
            context="\n".join(c["text"] for c in context), answer=answer["answer"],
        )
        record(usage, ms)
        grade = JudgeOutput.model_validate(judge)
        result["faithfulness"] = grade.faithfulness_score
        result["passed"] = grade.verdict == "faithful" and not grade.unsupported_claims
    except SynthesisError as exc:
        record(exc.usage, exc.latency_ms)
        result["error"] = "provider_error" if exc.reason is Failure.PROVIDER else "invalid_model_output"
        result["reason"] = exc.reason.name.lower()
        result["detail"] = exc.detail
        result["partial"] = exc.partial is not None
    except ModelOutputError as exc:
        record(exc.usage, exc.latency_ms)
        result["error"] = "invalid_model_output"
    except (OpenAIError, TimeoutError, ConnectionError):
        # Provider messages may include request details. Keep only the stage.
        result["error"] = "provider_error"
    except ValueError:
        result["error"] = "invalid_response"
    if "error" in result:
        result["stage"] = stage
    return result


async def run_faithfulness_eval() -> list[dict]:
    client = MCPClient(offline_registry())
    return [await live_case(client, case) for case in EVAL_CASES if case.id.startswith("eval-")]


async def benchmark(live: bool) -> dict:
    checks = {"rbac": permission_matrix(), "guardrails": guardrail_checks(),
              "answers": await answer_checks()}
    cases = await _evaluate_retrieval()
    positives = [r for r in cases if r["has_target"]]
    negatives = [r for r in cases if not r["has_target"]]
    load = await concurrent_checks()
    summary = {
        "cases": len(cases), "passed": sum(r["passed"] for r in cases),
        "precision_at_3": mean(r["precision_at_k"] for r in positives),
        "recall_at_3": mean(r["recall_at_k"] for r in positives),
        "mrr": mean(r["reciprocal_rank"] for r in positives),
        "no_hit_accuracy": mean(r["passed"] for r in negatives),
        **{f"concurrent_{k}": v for k, v in load.items()},
    }
    ok = summary["passed"] == len(cases) and load["passed"] == load["requests"]
    for group, results in checks.items():
        summary[group + "_passed"] = sum(results.values())
        summary[group + "_total"] = len(results)
        ok = ok and all(results.values())
    report = dict(summary=summary, checks=checks, cases=cases, passed=ok)
    if live and ok:
        grades = await run_faithfulness_eval()
        report["live"] = grades
        report["passed"] = bool(grades) and all(r["passed"] for r in grades)
        summary["live_retries"] = sum("retry_reason" in r for r in grades)
        summary["provider_errors"] = sum(r.get("error") == "provider_error" for r in grades)
        summary["live_cases"] = len(grades)
        summary["live_passed"] = sum(r["passed"] for r in grades)
        for key in ("tokens", "cost_usd", "model_ms"):
            summary["live_" + key] = sum(r[key] for r in grades)
        scores = [r["faithfulness"] for r in grades if "faithfulness" in r]
        summary["judged"] = len(scores)
        if scores:
            summary["faithfulness"] = mean(scores)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace-metrics", action="store_true", help="Send aggregate metrics to LangSmith")
    parser.add_argument("--live", action="store_true", help="Run paid synthesis and judging on the original suite")
    parser.add_argument("--report", type=Path, help="Write a JSON regression report")
    args = parser.parse_args()
    if args.live and not settings.openai_api_key:
        parser.error("--live requires an OpenAI API key")
    report = asyncio.run(benchmark(args.live))
    print(json.dumps(report["summary"], indent=2))
    for group, checks in report["checks"].items():
        for name, passed in checks.items():
            if not passed:
                print("FAIL", group, name)
    for group in ("cases", "live"):
        for row in report.get(group, []):
            if not row["passed"]:
                reason = [row[key] for key in ("stage", "error") if key in row]
                print("FAIL", group, row["id"], *reason)
    if args.report:
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.trace_metrics:
        name = "Live synthesis evaluation" if args.live else "Offline retrieval evaluation"
        with trace_metrics(name, root=True) as metrics:
            metrics.update(report["summary"])
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
