"""
Splits document text into smaller, searchable chunks. It keeps paragraphs
together when possible and starts a new chunk before the size limit is
exceeded. Most synthetic documents are short, so they usually remain as one
chunk, but the same logic also supports longer documents.
"""
from __future__ import annotations

MAX_CHUNK_CHARS = 800

def chunk_document(doc_id: str, text: str) -> list[dict]:
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()] or [text.strip()]
    chunks: list[dict] = []
    buffer = ""
    idx = 0

    def flush():
        nonlocal buffer, idx
        if buffer.strip():
            chunks.append({"chunk_id": f"{doc_id}::{idx}", "text": buffer.strip()})
            idx += 1
        buffer = ""

    for para in paragraphs:
        if len(buffer) + len(para) + 2 > MAX_CHUNK_CHARS and buffer:
            flush()
        buffer = f"{buffer}\n\n{para}" if buffer else para
    flush()
    return chunks
