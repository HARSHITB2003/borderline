"""Structure-aware chunker.

Naive 512-token chunks are wrong for legal text. Each section/paragraph of a
rule, statement of changes, or judgment is its own logical unit and should be
its own chunk. We respect those boundaries.

For very long sections (>1000 tokens), we split with overlap and preserve the
section header on each split so retrieval can still identify the source.
"""
from __future__ import annotations

import re
from typing import Iterable

from pipeline.types import Chunk, DocMetadata


_HEADING_RE = re.compile(r"^#\s+(.+)$", re.MULTILINE)
_SECTION_REF_RE = re.compile(
    r"\b(?:SW|ST|GR|IF|EUS|FP|LR|EL|paragraph|section|s\.?|§)\s*"
    r"(\d+(?:\.\d+)?[A-Z]?(?:\(\d+[A-Z]?\))?)",
    re.IGNORECASE,
)
_LONG_TOKEN_THRESHOLD = 1000


def estimate_tokens(text: str) -> int:
    """Rough token count: ~4 chars per token for English prose."""
    return max(1, len(text) // 4)


def _extract_section_ref(heading: str, doc_id: str) -> str:
    """Pull a clean section reference from a heading, falling back to the doc_id suffix."""
    m = _SECTION_REF_RE.search(heading)
    if m:
        return m.group(0).strip()
    if "::" in doc_id:
        return doc_id.split("::", 1)[1].replace("-", " ")
    return heading[:60]


def _split_long(text: str, max_tokens: int = _LONG_TOKEN_THRESHOLD, overlap: int = 80) -> list[str]:
    """Split a long block at sentence boundaries with overlap. Preserves leading header line."""
    if estimate_tokens(text) <= max_tokens:
        return [text]
    lines = text.splitlines()
    header = lines[0] if lines and lines[0].startswith("#") else ""
    body = "\n".join(lines[1:]) if header else text
    sentences = re.split(r"(?<=[.!?])\s+", body)
    chunks: list[str] = []
    current: list[str] = []
    current_tokens = 0
    for sent in sentences:
        st = estimate_tokens(sent)
        if current_tokens + st > max_tokens and current:
            block = ("\n".join([header, " ".join(current)]) if header else " ".join(current)).strip()
            chunks.append(block)
            tail = current[-3:]
            current = list(tail)
            current_tokens = sum(estimate_tokens(s) for s in current)
        current.append(sent)
        current_tokens += st
    if current:
        block = ("\n".join([header, " ".join(current)]) if header else " ".join(current)).strip()
        chunks.append(block)
    return chunks


def chunk_document(metadata: DocMetadata, body: str) -> list[Chunk]:
    """Chunk a single document. Each markdown H1 boundary becomes one chunk; long sections split."""
    headings = list(_HEADING_RE.finditer(body))
    out: list[Chunk] = []

    if not headings:
        # whole body, single chunk (or split if long)
        for i, piece in enumerate(_split_long(body)):
            section_ref = _extract_section_ref(piece.split("\n", 1)[0] if piece else "", metadata.doc_id)
            chunk_id = f"{metadata.doc_id}::part-{i}" if i > 0 else metadata.doc_id
            out.append(Chunk(
                chunk_id=chunk_id,
                doc_id=metadata.doc_id,
                section_ref=section_ref,
                text=piece.strip(),
                tokens=estimate_tokens(piece),
                metadata=metadata,
            ))
        return out

    for idx, h in enumerate(headings):
        start = h.start()
        end = headings[idx + 1].start() if idx + 1 < len(headings) else len(body)
        block = body[start:end].strip()
        heading_text = h.group(1)
        section_ref = _extract_section_ref(heading_text, metadata.doc_id)

        for j, piece in enumerate(_split_long(block)):
            suffix = f"::part-{j}" if j > 0 else ""
            chunk_id = (
                metadata.doc_id if (idx == 0 and j == 0 and len(headings) == 1)
                else f"{metadata.doc_id}#{idx}{suffix}"
            )
            # if the doc_id itself encodes a section_ref (post `::`), use it directly
            if "::" in metadata.doc_id and idx == 0 and j == 0:
                chunk_id = metadata.doc_id
            out.append(Chunk(
                chunk_id=chunk_id,
                doc_id=metadata.doc_id,
                section_ref=section_ref,
                text=piece,
                tokens=estimate_tokens(piece),
                metadata=metadata,
            ))
    return out


def chunk_corpus(parsed: Iterable[tuple[DocMetadata, str]]) -> list[Chunk]:
    """Chunk every document in a parsed corpus."""
    out: list[Chunk] = []
    for metadata, body in parsed:
        out.extend(chunk_document(metadata, body))
    return out
