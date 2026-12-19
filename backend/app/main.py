from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import chat, flow, users

settings = get_settings()

app = FastAPI(
    title="Enterprise Knowledge Search API",
    description="Secure, permission-aware multi-agent RAG assistant over Wiki/Notion/Slack/SharePoint.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat.router)
app.include_router(flow.router)
app.include_router(users.router)


@app.get("/api/health")
async def health() -> dict:
    return {
        "status": "ok",
        "env": settings.app_env,
        "llm_provider": settings.llm_provider,
        "embedding_provider": "tfidf" if settings.llm_provider == "local" else settings.embedding_provider,
    }
