from __future__ import annotations

from fastapi import APIRouter

from app.data.synthetic_data import get_synthetic_users

router = APIRouter()


@router.get("/api/users")
async def list_users() -> dict:
    return {"users": get_synthetic_users()}
