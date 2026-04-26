"""Borderline pipeline configuration. Read from .env, with sensible free-tier defaults."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
CORPUS_DIR = ROOT / "corpus"
RAW_DIR = CORPUS_DIR / "raw"
PARSED_DIR = CORPUS_DIR / "parsed"
CHUNKS_DIR = CORPUS_DIR / "chunks"
EVAL_DIR = ROOT / "eval"


@dataclass(frozen=True)
class Config:
    anthropic_api_key: str | None
    groq_api_key: str | None
    groq_model: str
    openai_api_key: str | None
    cohere_api_key: str | None

    storage_backend: str
    sqlite_path: Path
    supabase_db_url: str | None

    refusal_threshold: float
    top_k_retrieve: int
    top_k_rerank: int
    top_k_context: int

    synthesis_model: str
    embedding_model_openai: str
    embedding_model_local: str
    rerank_model: str

    @property
    def synthesis_provider(self) -> str:
        if self.groq_api_key:
            return "groq"
        if self.anthropic_api_key:
            return "anthropic"
        return "skeleton"

    @property
    def synthesis_provider_model(self) -> str:
        if self.synthesis_provider == "groq":
            return self.groq_model
        if self.synthesis_provider == "anthropic":
            return self.synthesis_model
        return "skeleton"

    @property
    def use_openai_embeddings(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def use_cohere_rerank(self) -> bool:
        return bool(self.cohere_api_key)

    @property
    def embedding_dim(self) -> int:
        if self.use_openai_embeddings:
            return 3072
        # bge-small-en-v1.5 is 384-dim; bge-large is 1024
        if "large" in self.embedding_model_local:
            return 1024
        if "base" in self.embedding_model_local:
            return 768
        return 384


def load_config() -> Config:
    return Config(
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
        groq_api_key=os.getenv("GROQ_API_KEY") or None,
        groq_model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
        openai_api_key=os.getenv("OPENAI_API_KEY") or None,
        cohere_api_key=os.getenv("COHERE_API_KEY") or None,
        storage_backend=os.getenv("STORAGE_BACKEND", "sqlite"),
        sqlite_path=ROOT / ".borderline.sqlite",
        supabase_db_url=os.getenv("SUPABASE_DB_URL") or None,
        refusal_threshold=float(os.getenv("REFUSAL_THRESHOLD", "0.65")),
        top_k_retrieve=int(os.getenv("TOP_K_RETRIEVE", "30")),
        top_k_rerank=int(os.getenv("TOP_K_RERANK", "8")),
        top_k_context=int(os.getenv("TOP_K_CONTEXT", "6")),
        synthesis_model=os.getenv("SYNTHESIS_MODEL", "claude-sonnet-4-5"),
        embedding_model_openai=os.getenv("EMBEDDING_MODEL_OPENAI", "text-embedding-3-large"),
        embedding_model_local=os.getenv("EMBEDDING_MODEL_LOCAL", "BAAI/bge-small-en-v1.5"),
        rerank_model=os.getenv("RERANK_MODEL", "rerank-english-v3.0"),
    )


CONFIG = load_config()
