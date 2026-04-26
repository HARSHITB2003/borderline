"""Embedding generation.

Uses OpenAI text-embedding-3-large when OPENAI_API_KEY is set; otherwise falls
back to a local sentence-transformers model (BAAI/bge-small-en-v1.5 by default).
The local fallback keeps the project to zero monetary cost during development.
"""
from __future__ import annotations

import logging
from typing import Sequence

import numpy as np

from pipeline.config import CONFIG, Config

log = logging.getLogger(__name__)


class Embedder:
    """Common interface across providers."""

    def __init__(self, config: Config = CONFIG):
        self.config = config
        self._openai_client = None
        self._local_model = None
        self._dim = config.embedding_dim
        self._mode = "openai" if config.use_openai_embeddings else "local"

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def dim(self) -> int:
        return self._dim

    @property
    def model_name(self) -> str:
        return (
            self.config.embedding_model_openai
            if self._mode == "openai"
            else self.config.embedding_model_local
        )

    def _load_local(self):
        if self._local_model is None:
            from sentence_transformers import SentenceTransformer
            log.info("loading local embedder %s", self.config.embedding_model_local)
            self._local_model = SentenceTransformer(self.config.embedding_model_local)
            # set dim from the actual model so config.embedding_dim is consistent
            self._dim = self._local_model.get_sentence_embedding_dimension()
        return self._local_model

    def _load_openai(self):
        if self._openai_client is None:
            from openai import OpenAI
            self._openai_client = OpenAI(api_key=self.config.openai_api_key)
        return self._openai_client

    def embed_batch(self, texts: Sequence[str]) -> np.ndarray:
        """Return float32 [n, dim]."""
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        if self._mode == "openai":
            client = self._load_openai()
            # OpenAI batch limit ~2048; respect 100 like the spec recommends
            out: list[list[float]] = []
            for i in range(0, len(texts), 100):
                batch = list(texts[i : i + 100])
                resp = client.embeddings.create(
                    model=self.config.embedding_model_openai,
                    input=batch,
                )
                out.extend(d.embedding for d in resp.data)
            return np.array(out, dtype=np.float32)
        else:
            model = self._load_local()
            arr = model.encode(
                list(texts),
                batch_size=32,
                show_progress_bar=False,
                normalize_embeddings=True,
                convert_to_numpy=True,
            )
            return arr.astype(np.float32)

    def embed_query(self, text: str) -> np.ndarray:
        """Return float32 [dim]. Some retriever models prefer a query prefix; we keep it simple."""
        return self.embed_batch([text])[0]


_singleton: Embedder | None = None


def get_embedder() -> Embedder:
    global _singleton
    if _singleton is None:
        _singleton = Embedder()
    return _singleton
