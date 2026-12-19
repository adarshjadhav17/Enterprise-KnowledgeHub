from __future__ import annotations

import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.agents.llm import ModelOutputError
from app.connectors.base import SourceUnavailable
from app.data.synthetic_data import find_synthetic_user
from app.models.schemas import EventType, TraceEvent
from app.orchestrator.graph import run_orchestration

router = APIRouter()


@router.websocket("/ws/chat")
async def chat_ws(websocket: WebSocket) -> None:
    """
    Single WebSocket for the whole demo: client sends one JSON message with
    the employee's question + selected persona (user_id), server streams
    back every TraceEvent as the multi-agent graph executes, ending with a
    RUN_COMPLETED event whose payload is the final cited answer.
    """
    await websocket.accept()
    try:
        raw = await websocket.receive_text()
        request = json.loads(raw)
        query = request.get("query", "").strip()
        user_id = request.get("user_id", "")

        user = find_synthetic_user(user_id)
        if not query or not user:
            await websocket.send_json(TraceEvent(
                event_type=EventType.ERROR, run_id="n/a",
                message="Missing query or unknown user_id.",
            ).model_dump(mode="json"))
            return

        async def emit(event: TraceEvent) -> None:
            await websocket.send_json(event.model_dump(mode="json"))

        await run_orchestration(query, user, emit)

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        message = "Search failed. Please retry."
        if isinstance(exc, ModelOutputError):
            message = "The search plan failed validation. Please retry."
        elif isinstance(exc, SourceUnavailable):
            message = "Selected knowledge sources are unavailable. Please retry."
        try:
            await websocket.send_json(TraceEvent(
                event_type=EventType.ERROR, run_id="n/a", message=message,
            ).model_dump(mode="json"))
        except Exception:
            pass
    finally:
        try:
            await websocket.close()
        except Exception:
            pass
