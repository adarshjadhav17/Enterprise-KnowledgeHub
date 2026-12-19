from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from enum import Enum
from time import perf_counter

from openai import OpenAIError
from pydantic import ValidationError

from app.agents.llm import ModelOutputError, call_llm_json
from app.config import get_settings
from app.models.knowledge import require_unique_chunks
from app.models.model_outputs import SynthesisOutput
from app.models.schemas import TokenUsage
from app.security.evidence import EvidenceConflict, check_claims, is_extractive_section

_MARKER = re.compile(r"\[([1-9][0-9]*)\]")


class Failure(Enum):
    """Only these fixed messages can enter a repair prompt or trace."""
    JSON = "The response was not a JSON object."
    SCHEMA = "The fields or their types did not match the answer schema."
    SYNTAX = "Inline citations must use individual numbered brackets."
    POSITION = "A citation was missing or referenced an unavailable position."
    IDS = "Citation IDs did not match the numbered sources in order of first use."
    COUNT = "Each distinct citation needs exactly one evidence quote."
    SHORT = "An evidence quote was too short."
    QUOTE = "An evidence quote was absent from its cited source body."
    CLAIM = "A quantity, date or negation conflicted with the evidence, or a claim was uncited."
    PROVIDER = "The provider could not complete the verification retry."


class CitationError(ValueError):
    def __init__(self, reason: Failure):
        super().__init__(reason.value)
        self.reason = reason


class SynthesisError(ModelOutputError):
    def __init__(
        self, usage: TokenUsage, latency_ms: float, model: str, reason: Failure,
        conflict: EvidenceConflict | None = None, partial: dict | None = None,
    ):
        super().__init__(usage, latency_ms, model)
        self.reason = reason
        self.conflict = conflict
        self.partial = partial

    @property
    def detail(self) -> str:
        return str(self.conflict) if self.conflict else self.reason.value


def abstention() -> dict:
    return {
        "answer": "I couldn’t find enough information in the sources available to you.",
        "citation_chunk_ids": [],
        "confidence": 0.0,
    }


def _format_chunks_for_prompt(chunks: list[dict]) -> str:
    lines = []
    for i, c in enumerate(chunks, start=1):
        lines.append(f"[{i}] (chunk_id={c['chunk_id']}, source={c['source']}, title={c['title']})\n{c['text']}")
    return "\n\n".join(lines)


def validate_answer(raw: dict, context: list[dict]) -> dict:
    result = SynthesisOutput.model_validate(raw)
    if not result.answer and not result.citation_chunk_ids and not result.evidence_quotes and result.confidence == 0:
        return abstention()

    # Reject malformed or grouped markers, including a valid marker alongside a bad one.
    prose = _MARKER.sub("", result.answer)
    if "[" in prose or "]" in prose or not any(char.isalnum() for char in prose):
        raise CitationError(Failure.SYNTAX)
    markers = _MARKER.findall(result.answer)
    if any(len(n) > len(str(len(context))) for n in markers):
        raise CitationError(Failure.POSITION)
    positions = list(dict.fromkeys(int(n) for n in markers))
    if not positions or max(positions) > len(context):
        raise CitationError(Failure.POSITION)
    cited = [context[n - 1] for n in positions]
    if result.citation_chunk_ids != [chunk["chunk_id"] for chunk in cited]:
        raise CitationError(Failure.IDS)
    if len(result.evidence_quotes) != len(cited):
        raise CitationError(Failure.COUNT)
    for quote, chunk in zip(result.evidence_quotes, cited, strict=True):
        normalized = " ".join(quote.split())
        body = " ".join(chunk["text"].split())
        if len(normalized.split()) < min(3, len(body.split())):
            raise CitationError(Failure.SHORT)
        if not any(c.isalnum() for c in normalized) or normalized not in body:
            raise CitationError(Failure.QUOTE)
    check_claims(result.answer, dict(zip(positions, result.evidence_quotes, strict=True)))
    # Supporting excerpts are internal validation data, never part of the API payload.
    return result.model_dump(exclude={"evidence_quotes"})


def _verified_sections(raw: dict, chunks: list[dict]) -> dict | None:
    """Called only after global schema, position, ID and verbatim quote checks pass."""
    paragraphs = re.split(r"\n\s*\n", raw["answer"].strip())
    if len(paragraphs) < 2:
        return None
    quotes = dict(zip(raw["citation_chunk_ids"], raw["evidence_quotes"], strict=True))
    bodies = {i: chunk["text"] for i, chunk in enumerate(chunks, 1)}
    kept: list[str] = []
    kept_ids: list[str] = []
    for paragraph in paragraphs:
        positions = list(dict.fromkeys(int(n) for n in _MARKER.findall(paragraph)))
        if not positions or not is_extractive_section(paragraph, bodies):
            continue
        ids = [chunks[n - 1]["chunk_id"] for n in positions]
        try:
            validate_answer(dict(answer=paragraph, citation_chunk_ids=ids,
                                 evidence_quotes=[quotes[i] for i in ids], confidence=0.0), chunks)
        except (EvidenceConflict, CitationError):
            continue
        kept.append(paragraph)
        kept_ids.extend(ids)
    if not kept or len(kept) == len(paragraphs):
        return None
    return {
        "answer": "Partial answer. I couldn’t verify every section.\n\n" + "\n\n".join(kept),
        "citation_chunk_ids": list(dict.fromkeys(kept_ids)),
        "confidence": 0.0,
    }


async def _attempt(
    query: str, chunks: list[dict], context: str, correction: str = "",
) -> tuple[dict, TokenUsage, float, str]:
    try:
        parsed, usage, ms, model = await call_llm_json(
            "synthesis", query=query, permitted_chunks=context, correction=correction,
        )
    except ModelOutputError as exc:
        raise SynthesisError(exc.usage, exc.latency_ms, exc.model, Failure.JSON) from None
    try:
        return validate_answer(parsed, chunks), usage, ms, model
    except ValidationError:
        reason = Failure.SCHEMA
    except EvidenceConflict as conflict:
        partial = _verified_sections(parsed, chunks) if correction else None
        raise SynthesisError(usage, ms, model, Failure.CLAIM, conflict, partial) from None
    except CitationError as exc:
        reason = exc.reason
    raise SynthesisError(usage, ms, model, reason)


def _combined(first: TokenUsage, second: TokenUsage) -> TokenUsage:
    return TokenUsage(
        input_tokens=first.input_tokens + second.input_tokens,
        output_tokens=first.output_tokens + second.output_tokens,
        total_tokens=first.total_tokens + second.total_tokens,
        cost_usd=round(first.cost_usd + second.cost_usd, 10),
    )


def _local_excerpts(context: list[dict]) -> dict:
    """Keep strong lexical matches, retaining their original citation positions."""
    floor = max(chunk["score"] for chunk in context) / 2
    matches = [(i, chunk) for i, chunk in enumerate(context, 1) if chunk["score"] >= floor]
    raw = {
        "answer": "\n\n".join(f"{chunk['text']} [{i}]" for i, chunk in matches),
        "citation_chunk_ids": [chunk["chunk_id"] for _, chunk in matches],
        "evidence_quotes": [chunk["text"] for _, chunk in matches],
        "confidence": 0.0,  # No model estimate in local mode.
    }
    try:
        return validate_answer(raw, context)
    except (EvidenceConflict, CitationError, ValidationError):
        return abstention()


async def run_synthesis(
    query: str, permitted_chunks: list[dict], *,
    on_retry: Callable[[Failure, str], Awaitable[None]] | None = None,
) -> tuple[dict, TokenUsage, float, str]:
    local = get_settings().llm_provider == "local"
    if not permitted_chunks:
        return abstention(), TokenUsage(), 0.0, "local" if local else "none"

    if any(c.get("allowed") is not True for c in permitted_chunks):
        raise ValueError("Synthesis requires explicitly permitted context")
    require_unique_chunks(permitted_chunks)
    if local:
        start = perf_counter()
        answer = _local_excerpts(permitted_chunks)
        return answer, TokenUsage(), (perf_counter() - start) * 1000, "local"
    context = _format_chunks_for_prompt(permitted_chunks)
    try:
        return await _attempt(query, permitted_chunks, context)
    except SynthesisError as exc:
        first_usage, first_ms, first_model = exc.usage, exc.latency_ms, exc.model
        reason, detail = exc.reason, exc.detail

    if on_retry:
        await on_retry(reason, detail)
    correction = f"Regenerate from the same sources. Correct this error: {detail} Use the exact supporting sentence if uncertain."
    start = perf_counter()
    try:
        answer, usage, ms, model = await _attempt(query, permitted_chunks, context, correction)
    except SynthesisError as exc:
        raise SynthesisError(
            _combined(first_usage, exc.usage), first_ms + exc.latency_ms, exc.model, exc.reason,
            exc.conflict, exc.partial,
        ) from None
    except (OpenAIError, TimeoutError, ConnectionError):
        elapsed = first_ms + (perf_counter() - start) * 1000
        raise SynthesisError(first_usage, elapsed, first_model, Failure.PROVIDER) from None
    return answer, _combined(first_usage, usage), first_ms + ms, model
