"""FastAPI backend for Borderline.

Endpoints:
  GET  /health              — basic liveness
  POST /query               — full pipeline, blocking JSON response
  POST /query/stream        — same pipeline, SSE stream of stage events + final result
  GET  /corpus/stats        — corpus size, doc-type breakdown
  GET  /about               — provider info, model names, refusal threshold
"""
from __future__ import annotations

import asyncio
import json
import logging
import sys
from collections import Counter
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

# allow `python -m uvicorn api.main:app` from the project root
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.config import CONFIG  # noqa: E402
from pipeline.embedding import get_embedder  # noqa: E402
from pipeline.ingestion import load_parsed_corpus  # noqa: E402
from pipeline.pipeline import run_pipeline  # noqa: E402
from pipeline.reranking import get_reranker  # noqa: E402
from pipeline.storage import get_store  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("borderline.api")


app = FastAPI(title="Borderline", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class QueryRequest(BaseModel):
    question: str


@app.get("/health")
def health() -> dict:
    store = get_store(dim=get_embedder().dim)
    return {"ok": True, "chunk_count": store.count()}


@app.get("/corpus/stats")
def corpus_stats() -> dict:
    parsed = load_parsed_corpus()
    by_type: Counter[str] = Counter()
    routes: Counter[str] = Counter()
    for md, _ in parsed:
        by_type[md.doc_type] += 1
        for r in md.applies_to_routes:
            routes[r] += 1
    store = get_store(dim=get_embedder().dim)
    return {
        "documents": len(parsed),
        "chunks_indexed": store.count(),
        "by_type": dict(by_type),
        "by_route": dict(routes),
    }


@app.get("/about")
def about() -> dict:
    embedder = get_embedder()
    reranker = get_reranker()
    return {
        "synthesis_provider": CONFIG.synthesis_provider,
        "synthesis_model": CONFIG.synthesis_provider_model,
        "synthesis_configured": CONFIG.synthesis_provider != "skeleton",
        "embedding_provider": embedder.mode,
        "embedding_model": embedder.model_name,
        "rerank_provider": reranker.mode,
        "rerank_model": reranker.model_name,
        "refusal_threshold": CONFIG.refusal_threshold,
        "top_k_retrieve": CONFIG.top_k_retrieve,
        "top_k_rerank": CONFIG.top_k_rerank,
        "top_k_context": CONFIG.top_k_context,
        "storage_backend": CONFIG.storage_backend,
    }


@app.post("/query")
async def query(req: QueryRequest) -> dict:
    result = await run_pipeline(req.question)
    return result.__dict__


@app.post("/query/stream")
async def query_stream(req: QueryRequest):
    """SSE stream so the frontend can show stage progress live."""
    queue: asyncio.Queue = asyncio.Queue()

    async def progress(payload: dict):
        await queue.put({"event": "stage", "data": json.dumps(payload)})

    async def runner():
        try:
            result = await run_pipeline(req.question, progress=progress)
            await queue.put({"event": "result", "data": json.dumps(result.__dict__)})
        except Exception as e:
            log.exception("pipeline failed")
            await queue.put({"event": "error", "data": json.dumps({"error": str(e)})})
        finally:
            await queue.put({"event": "done", "data": "{}"})

    task = asyncio.create_task(runner())

    async def event_gen():
        while True:
            evt = await queue.get()
            yield evt
            if evt["event"] == "done":
                break
        await task  # ensure exceptions surface

    return EventSourceResponse(event_gen())
