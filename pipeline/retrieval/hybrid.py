"""Hybrid retrieval: BM25 + dense vector search merged via reciprocal rank fusion.

RRF is preferred over weighted score averaging because it does not require
score calibration between the two modalities, which is notoriously hard.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Sequence

from pipeline.embedding import get_embedder
from pipeline.storage import get_store
from pipeline.types import RetrievedChunk

log = logging.getLogger(__name__)


@dataclass
class RetrievalTrace:
    """Per-stage diagnostics, surfaced in the UI Retrieval Trace panel."""
    bm25_top: list[dict]
    vector_top: list[dict]
    rrf_top: list[dict]
    bm25_count: int
    vector_count: int
    bm25_ms: int
    vector_ms: int
    rrf_ms: int


def reciprocal_rank_fusion(
    result_lists: Sequence[Sequence[RetrievedChunk]],
    k: int = 60,
) -> list[RetrievedChunk]:
    """Merge multiple ranked lists via RRF. Higher score = better."""
    by_id: dict[str, RetrievedChunk] = {}
    scores: dict[str, float] = {}
    for results in result_lists:
        for rank, item in enumerate(results, start=1):
            cid = item.chunk.chunk_id
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
            if cid not in by_id:
                by_id[cid] = item
            else:
                # merge per-source scores so the trace shows both
                kept = by_id[cid]
                kept.bm25_score = max(kept.bm25_score, item.bm25_score)
                kept.vector_score = max(kept.vector_score, item.vector_score)
    ranked = sorted(by_id.values(), key=lambda r: -scores[r.chunk.chunk_id])
    for r in ranked:
        r.rrf_score = scores[r.chunk.chunk_id]
    return ranked


async def _bm25_async(query: str, k: int) -> list[RetrievedChunk]:
    return await asyncio.to_thread(get_store().bm25_search, query, k)


async def _vector_async(query: str, k: int) -> list[RetrievedChunk]:
    emb = await asyncio.to_thread(get_embedder().embed_query, query)
    return await asyncio.to_thread(get_store().vector_search, emb, k)


async def hybrid_retrieve(
    query: str, k: int = 30, rrf_k: int = 60,
) -> tuple[list[RetrievedChunk], RetrievalTrace]:
    """Run BM25 and vector search in parallel and merge with RRF."""
    import time

    t0 = time.perf_counter()
    bm25_task = asyncio.create_task(_bm25_async(query, k))
    vec_task = asyncio.create_task(_vector_async(query, k))
    bm25_results, vector_results = await asyncio.gather(bm25_task, vec_task)
    t_par = int((time.perf_counter() - t0) * 1000)

    t1 = time.perf_counter()
    merged = reciprocal_rank_fusion([bm25_results, vector_results], k=rrf_k)
    rrf_ms = int((time.perf_counter() - t1) * 1000)

    trace = RetrievalTrace(
        bm25_top=[
            {"chunk_id": r.chunk.chunk_id, "section_ref": r.chunk.section_ref, "score": round(r.bm25_score, 3)}
            for r in bm25_results[:5]
        ],
        vector_top=[
            {"chunk_id": r.chunk.chunk_id, "section_ref": r.chunk.section_ref, "score": round(r.vector_score, 3)}
            for r in vector_results[:5]
        ],
        rrf_top=[
            {"chunk_id": r.chunk.chunk_id, "section_ref": r.chunk.section_ref, "score": round(r.rrf_score, 4)}
            for r in merged[:8]
        ],
        bm25_count=len(bm25_results),
        vector_count=len(vector_results),
        bm25_ms=t_par,  # parallel; we report combined wall-time
        vector_ms=t_par,
        rrf_ms=rrf_ms,
    )
    return merged[:k], trace
