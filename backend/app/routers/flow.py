from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.observability.metrics import run_registry

router = APIRouter()


@router.get("/api/flow/runs")
async def list_runs() -> dict:
    return {"run_ids": run_registry.all_run_ids()}


@router.get("/api/flow/runs/{run_id}")
async def get_run(run_id: str) -> dict:
    events = run_registry.get(run_id)
    if not events:
        raise HTTPException(status_code=404, detail=f"No trace found for run_id={run_id}")
    return {
        "run_id": run_id,
        "event_count": len(events),
        "events": [e.model_dump(mode="json") for e in events],
    }
