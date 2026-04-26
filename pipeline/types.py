"""Shared dataclasses across the pipeline."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Optional

DocType = Literal[
    "primary_legislation",
    "appendix",
    "statement_of_changes",
    "case_law",
    "guidance",
]


@dataclass
class DocMetadata:
    doc_id: str
    title: str
    doc_type: DocType
    source_url: str
    published_date: str  # ISO date
    in_force_from: Optional[str] = None
    in_force_until: Optional[str] = None
    supersedes: list[str] = field(default_factory=list)
    superseded_by: list[str] = field(default_factory=list)
    applies_to_routes: list[str] = field(default_factory=list)
    section_numbering: str = "paragraph"
    ogl_licence: bool = True


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    section_ref: str
    text: str
    tokens: int
    metadata: DocMetadata

    def to_dict(self) -> dict:
        return {
            "chunk_id": self.chunk_id,
            "doc_id": self.doc_id,
            "section_ref": self.section_ref,
            "text": self.text,
            "tokens": self.tokens,
            "metadata": self.metadata.__dict__,
        }


@dataclass
class RetrievedChunk:
    chunk: Chunk
    bm25_score: float = 0.0
    vector_score: float = 0.0
    rrf_score: float = 0.0
    rerank_score: float = 0.0

    def to_card(self, citation_num: int) -> dict:
        m = self.chunk.metadata
        return {
            "n": citation_num,
            "chunk_id": self.chunk.chunk_id,
            "doc_id": self.chunk.doc_id,
            "title": m.title,
            "section_ref": self.chunk.section_ref,
            "text": self.chunk.text,
            "source_url": m.source_url,
            "published_date": m.published_date,
            "in_force_from": m.in_force_from,
            "in_force_until": m.in_force_until,
            "superseded_by": m.superseded_by,
            "rerank_score": round(self.rerank_score, 3),
        }
