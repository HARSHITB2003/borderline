"""Cross-encoder reranking.

Cohere Rerank v3 if COHERE_API_KEY is set; otherwise a local cross-encoder
(BAAI/bge-reranker-base) which is free and ships with sentence-transformers.

If neither is available, fall back to using the existing vector_score as the
rerank score — the system still works, but accuracy is lower.
"""
from __future__ import annotations

import logging
from typing import Optional

from pipeline.config import CONFIG, Config
from pipeline.types import RetrievedChunk

log = logging.getLogger(__name__)


class Reranker:
    def __init__(self, config: Config = CONFIG):
        self.config = config
        self._cohere = None
        self._cross = None
        self._mode = self._select_mode()

    def _select_mode(self) -> str:
        if self.config.use_cohere_rerank:
            return "cohere"
        try:
            import sentence_transformers  # noqa: F401
            return "cross"
        except Exception:
            return "fallback"

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def model_name(self) -> str:
        if self._mode == "cohere":
            return self.config.rerank_model
        if self._mode == "cross":
            return "BAAI/bge-reranker-base"
        return "vector-fallback"

    def _load_cohere(self):
        if self._cohere is None:
            import cohere
            self._cohere = cohere.Client(self.config.cohere_api_key)
        return self._cohere

    def _load_cross(self):
        if self._cross is None:
            from sentence_transformers import CrossEncoder
            log.info("loading cross-encoder BAAI/bge-reranker-base")
            self._cross = CrossEncoder("BAAI/bge-reranker-base", max_length=512)
        return self._cross

    def rerank(
        self, query: str, candidates: list[RetrievedChunk], top_n: int,
    ) -> list[RetrievedChunk]:
        if not candidates:
            return []
        if self._mode == "cohere":
            client = self._load_cohere()
            docs = [c.chunk.text for c in candidates]
            resp = client.rerank(
                query=query,
                documents=docs,
                top_n=min(top_n, len(candidates)),
                model=self.config.rerank_model,
            )
            out: list[RetrievedChunk] = []
            for r in resp.results:
                rc = candidates[r.index]
                rc.rerank_score = float(r.relevance_score)
                out.append(rc)
            return out
        if self._mode == "cross":
            model = self._load_cross()
            pairs = [[query, c.chunk.text] for c in candidates]
            scores = model.predict(pairs, batch_size=8, show_progress_bar=False)
            # bge-reranker outputs unnormalised logits; sigmoid-normalise to (0,1)
            import math
            for c, s in zip(candidates, scores):
                c.rerank_score = float(1 / (1 + math.exp(-float(s))))
            return sorted(candidates, key=lambda c: -c.rerank_score)[:top_n]
        # fallback: use existing vector_score (or RRF if no vector)
        for c in candidates:
            c.rerank_score = float(c.vector_score or c.rrf_score)
        return sorted(candidates, key=lambda c: -c.rerank_score)[:top_n]


_singleton: Optional[Reranker] = None


def get_reranker() -> Reranker:
    global _singleton
    if _singleton is None:
        _singleton = Reranker()
    return _singleton


def rerank(query: str, candidates: list[RetrievedChunk], top_n: int) -> list[RetrievedChunk]:
    return get_reranker().rerank(query, candidates, top_n)
