from __future__ import annotations

from app.models.knowledge import require_unique_chunks
from app.models.schemas import UserProfile
from app.security.rbac import filter_chunks


def run_permission_check(user: UserProfile, all_chunks: list[dict]) -> list[dict]:
    """Deterministic — see app/skills/permission_agent.skill.md for the policy
    this enforces. No LLM call: access decisions must be reproducible and
    cannot be influenced by prompt content."""
    require_unique_chunks(all_chunks)
    return filter_chunks(user, all_chunks)
