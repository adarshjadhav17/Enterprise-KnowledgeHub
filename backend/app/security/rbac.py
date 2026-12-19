"""
Role/attribute-based access control for retrieved chunks. This is the core
of the "secure, permission-aware search" value proposition — chunks are
filtered BEFORE they ever reach the LLM, so a confidential Finance doc can
never leak into an answer for a Sales rep, regardless of what the LLM does.
"""
from __future__ import annotations

from app.models.schemas import Sensitivity, UserProfile

_CLEARANCE_RANK = {Sensitivity.PUBLIC: 0, Sensitivity.INTERNAL: 1, Sensitivity.CONFIDENTIAL: 2}


def is_allowed(user: UserProfile, chunk_department: str, chunk_sensitivity: Sensitivity) -> tuple[bool, str | None]:
    if chunk_sensitivity == Sensitivity.PUBLIC:
        return True, None

    if chunk_sensitivity == Sensitivity.INTERNAL:
        if _CLEARANCE_RANK[user.clearance] >= _CLEARANCE_RANK[Sensitivity.INTERNAL]:
            return True, None
        return False, f"Requires INTERNAL clearance; {user.display_name} has {user.clearance.value}"

    if _CLEARANCE_RANK[user.clearance] < _CLEARANCE_RANK[Sensitivity.CONFIDENTIAL]:
        return False, f"Requires CONFIDENTIAL clearance; {user.display_name} has {user.clearance.value}"
    if user.department not in (chunk_department, "Executive"):
        return False, f"Confidential to {chunk_department}; {user.display_name} is in {user.department}"
    return True, None


def filter_chunks(user: UserProfile, chunks: list[dict]) -> list[dict]:
    annotated = []
    for chunk in chunks:
        allowed, reason = is_allowed(user, chunk["department"], chunk["sensitivity"])
        readers = chunk.get("reader_ids")
        if readers is not None and user.user_id not in readers:
            allowed, reason = False, "Access restricted by the source"
        # Do not propagate other users' identities into traces or synthesis.
        row = chunk.copy()
        if row.pop("reader_ids", None) is not None and not allowed:
            row.update(title="Restricted document", text="", url="")
        annotated.append({**row, "allowed": allowed, "denial_reason": reason})
    return annotated
