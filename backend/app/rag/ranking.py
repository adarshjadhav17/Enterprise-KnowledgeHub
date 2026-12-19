"""Rank approved candidates across sources without changing their permissions."""
from app.config import get_settings


def rank_candidates(chunks: list[dict]) -> list[dict]:
    settings = get_settings()
    floors = {"tfidf": settings.tfidf_min_score, "semantic": settings.semantic_min_score}

    def priority(chunk: dict) -> tuple[float, str]:
        # Compare the fraction of score range above each method's base floor.
        # Custom connectors supply their own normalized scores.
        floor = floors.get(chunk.get("retrieval_method"), 0.0)
        relative = (chunk.get("score", 0.0) - floor) / (1.0 - floor)
        return -relative, chunk["chunk_id"]

    return sorted(chunks, key=priority)


def select_context(ranked: list[dict]) -> list[dict]:
    """Apply the budget after RBAC. Preserve the rank order for inline citations."""
    limit = get_settings().max_context_chunks
    selected = []
    seen = set()
    for chunk in ranked:
        if not chunk["allowed"]:
            continue
        text = " ".join(chunk["text"].split())
        if text in seen:
            continue
        selected.append(chunk)
        seen.add(text)
        if len(selected) == limit:
            break
    return selected
