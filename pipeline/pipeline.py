"""End-to-end query orchestration.

Stages, in order:
  1. BM25 + vector search in parallel
  2. Reciprocal rank fusion
  3. Cross-encoder reranking
  4. Refusal threshold check
  5. Claude synthesis with citations

Returns a structured result that the API can stream stage-by-stage and the
frontend can render as the answer + source cards + retrieval trace.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import AsyncIterator, Optional

from pipeline.config import CONFIG, Config
from pipeline.embedding import get_embedder
from pipeline.reranking import get_reranker, rerank
from pipeline.retrieval import hybrid_retrieve
from pipeline.retrieval.hybrid import RetrievalTrace
from pipeline.synthesis import format_chunks, synthesise, SynthesisResult
from pipeline.types import RetrievedChunk

log = logging.getLogger(__name__)


@dataclass
class PipelineResult:
    question: str
    answer: str
    refused: bool
    refusal_threshold: float
    cited: list[dict]
    all_top_chunks: list[dict]
    trace: dict
    timings_ms: dict
    pipeline_meta: dict
    synthesis_meta: dict
    notes: list[str] = field(default_factory=list)


def _trace_to_dict(t: RetrievalTrace) -> dict:
    return {
        "bm25_top": t.bm25_top,
        "vector_top": t.vector_top,
        "rrf_top": t.rrf_top,
        "bm25_count": t.bm25_count,
        "vector_count": t.vector_count,
        "bm25_ms": t.bm25_ms,
        "vector_ms": t.vector_ms,
        "rrf_ms": t.rrf_ms,
    }


async def run_pipeline(
    question: str,
    config: Config = CONFIG,
    progress: Optional[callable] = None,
) -> PipelineResult:
    """Run the full retrieval-and-synthesis pipeline.

    `progress` is an optional async-or-sync callable invoked with stage events:
        progress({"stage": "bm25", "status": "started"})
        progress({"stage": "bm25", "status": "completed", "ms": 320})
    """
    notes: list[str] = []
    timings: dict[str, int] = {}

    async def emit(payload: dict):
        if progress is None:
            return
        try:
            res = progress(payload)
            if asyncio.iscoroutine(res):
                await res
        except Exception:
            log.exception("progress callback raised")

    # --- stage 1+2: hybrid retrieval ---
    await emit({"stage": "retrieval", "status": "started"})
    t0 = time.perf_counter()
    merged, trace = await hybrid_retrieve(question, k=config.top_k_retrieve)
    timings["retrieval"] = int((time.perf_counter() - t0) * 1000)
    await emit({"stage": "retrieval", "status": "completed", "ms": timings["retrieval"]})

    if not merged:
        result = await _empty_corpus_refusal(question, config)
        return result

    # --- stage 3: reranking ---
    await emit({"stage": "rerank", "status": "started"})
    t1 = time.perf_counter()
    rerank_input = merged[: max(config.top_k_rerank * 4, 16)]
    reranked = await asyncio.to_thread(
        rerank, question, rerank_input, config.top_k_rerank,
    )
    timings["rerank"] = int((time.perf_counter() - t1) * 1000)
    await emit({"stage": "rerank", "status": "completed", "ms": timings["rerank"]})

    # --- stage 4: refusal threshold ---
    top_score = reranked[0].rerank_score if reranked else 0.0
    should_refuse = top_score < config.refusal_threshold
    if should_refuse:
        notes.append(
            f"top reranker score {round(top_score, 3)} < threshold {config.refusal_threshold} "
            "→ refusing rather than fabricating an answer"
        )

    context_chunks = reranked[: config.top_k_context]

    # --- stage 5: synthesis ---
    await emit({"stage": "synthesis", "status": "started"})
    t2 = time.perf_counter()
    syn = await asyncio.to_thread(synthesise, question, context_chunks, should_refuse, config)
    timings["synthesis"] = int((time.perf_counter() - t2) * 1000)
    await emit({"stage": "synthesis", "status": "completed", "ms": timings["synthesis"]})

    # --- assemble cited cards ---
    cited_cards: list[dict] = []
    if syn.refused:
        # render the closest chunks for context
        for i, rc in enumerate(context_chunks[:3], start=1):
            cited_cards.append(rc.to_card(i))
    else:
        cited_set = set(syn.cited_indices)
        for i, rc in enumerate(context_chunks, start=1):
            if i in cited_set:
                cited_cards.append(rc.to_card(i))
        # if Claude cited beyond our context (rare), or cited none, fall back to top-N
        if not cited_cards:
            for i, rc in enumerate(context_chunks[:3], start=1):
                cited_cards.append(rc.to_card(i))
            notes.append("synthesis emitted no citations; rendering top 3 reranked chunks")

    all_top = [
        {**rc.to_card(i), "rrf_score": round(rc.rrf_score, 4), "bm25_score": round(rc.bm25_score, 3),
         "vector_score": round(rc.vector_score, 3)}
        for i, rc in enumerate(reranked, start=1)
    ]

    embedder = get_embedder()
    reranker = get_reranker()

    return PipelineResult(
        question=question,
        answer=syn.answer,
        refused=syn.refused,
        refusal_threshold=config.refusal_threshold,
        cited=cited_cards,
        all_top_chunks=all_top,
        trace=_trace_to_dict(trace),
        timings_ms={**timings, "total": sum(timings.values())},
        pipeline_meta={
            "embedding_provider": embedder.mode,
            "embedding_model": embedder.model_name,
            "rerank_provider": reranker.mode,
            "rerank_model": reranker.model_name,
            "top_k_retrieve": config.top_k_retrieve,
            "top_k_rerank": config.top_k_rerank,
            "top_k_context": config.top_k_context,
            "max_rerank_score": round(top_score, 3),
            "refusal_triggered": syn.refused,
        },
        synthesis_meta={
            "model": syn.model,
            "input_tokens": syn.input_tokens,
            "output_tokens": syn.output_tokens,
            "cited_indices": syn.cited_indices,
        },
        notes=notes + syn.notes,
    )


async def _empty_corpus_refusal(question: str, config: Config) -> PipelineResult:
    msg = (
        "I cannot answer this question. The corpus is empty or no chunks were retrieved. "
        "Run the ingestion script (scripts/ingest.py) before querying."
    )
    return PipelineResult(
        question=question,
        answer=msg,
        refused=True,
        refusal_threshold=config.refusal_threshold,
        cited=[],
        all_top_chunks=[],
        trace={},
        timings_ms={"total": 0},
        pipeline_meta={"refusal_triggered": True, "max_rerank_score": 0.0},
        synthesis_meta={"model": "n/a", "input_tokens": 0, "output_tokens": 0, "cited_indices": []},
        notes=["empty corpus"],
    )
