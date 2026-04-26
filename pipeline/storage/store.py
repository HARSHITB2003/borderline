"""Vector + BM25 storage.

Two backends:

  - sqlite (default, free): a single .borderline.sqlite file with two tables.
    Vectors are stored as float32 blobs; we score by dot product on
    normalised vectors. BM25 uses sqlite's fts5 with porter stemming.
  - postgres (production): pgvector for vector similarity, tsvector + ts_rank
    for BM25-style scoring. Mirrors the schema described in the README.

Both backends expose the same VectorStore interface so the rest of the
pipeline does not care which is in use.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import struct
from pathlib import Path
from typing import Optional

import numpy as np

from pipeline.config import CONFIG, Config
from pipeline.types import Chunk, DocMetadata, RetrievedChunk

log = logging.getLogger(__name__)


def _vec_to_blob(v: np.ndarray) -> bytes:
    return struct.pack(f"{v.shape[0]}f", *v.astype(np.float32).tolist())


def _blob_to_vec(b: bytes, dim: int) -> np.ndarray:
    return np.array(struct.unpack(f"{dim}f", b), dtype=np.float32)


class VectorStore:
    """Abstract interface."""

    def upsert_chunks(self, chunks: list[Chunk], embeddings: np.ndarray) -> None:
        raise NotImplementedError

    def vector_search(self, query_emb: np.ndarray, k: int) -> list[RetrievedChunk]:
        raise NotImplementedError

    def bm25_search(self, query: str, k: int) -> list[RetrievedChunk]:
        raise NotImplementedError

    def get_chunk(self, chunk_id: str) -> Optional[Chunk]:
        raise NotImplementedError

    def count(self) -> int:
        raise NotImplementedError


class SqliteStore(VectorStore):
    def __init__(self, path: Path, dim: int):
        self.path = path
        self.dim = dim
        # check_same_thread=False so async/threadpool stages can share the connection.
        # writes are serialised in upsert_chunks; reads are fine concurrently.
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        c = self.conn.cursor()
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS chunks (
              chunk_id TEXT PRIMARY KEY,
              doc_id TEXT NOT NULL,
              section_ref TEXT NOT NULL,
              text TEXT NOT NULL,
              tokens INTEGER NOT NULL,
              metadata TEXT NOT NULL,
              embedding BLOB NOT NULL,
              dim INTEGER NOT NULL
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
              chunk_id UNINDEXED,
              text,
              tokenize='porter unicode61'
            );
            """
        )
        self.conn.commit()

    def count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]

    def upsert_chunks(self, chunks: list[Chunk], embeddings: np.ndarray) -> None:
        assert len(chunks) == embeddings.shape[0], "chunk/embedding length mismatch"
        c = self.conn.cursor()
        for chunk, emb in zip(chunks, embeddings):
            c.execute(
                """
                INSERT OR REPLACE INTO chunks
                  (chunk_id, doc_id, section_ref, text, tokens, metadata, embedding, dim)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    chunk.chunk_id,
                    chunk.doc_id,
                    chunk.section_ref,
                    chunk.text,
                    chunk.tokens,
                    json.dumps(chunk.metadata.__dict__),
                    _vec_to_blob(emb),
                    int(emb.shape[0]),
                ),
            )
            c.execute("DELETE FROM chunks_fts WHERE chunk_id = ?", (chunk.chunk_id,))
            c.execute(
                "INSERT INTO chunks_fts (chunk_id, text) VALUES (?, ?)",
                (chunk.chunk_id, chunk.text),
            )
        self.conn.commit()

    def _row_to_chunk(self, row: sqlite3.Row) -> Chunk:
        meta = json.loads(row["metadata"])
        return Chunk(
            chunk_id=row["chunk_id"],
            doc_id=row["doc_id"],
            section_ref=row["section_ref"],
            text=row["text"],
            tokens=row["tokens"],
            metadata=DocMetadata(**meta),
        )

    def get_chunk(self, chunk_id: str) -> Optional[Chunk]:
        row = self.conn.execute("SELECT * FROM chunks WHERE chunk_id = ?", (chunk_id,)).fetchone()
        return self._row_to_chunk(row) if row else None

    def vector_search(self, query_emb: np.ndarray, k: int) -> list[RetrievedChunk]:
        rows = self.conn.execute(
            "SELECT chunk_id, doc_id, section_ref, text, tokens, metadata, embedding, dim FROM chunks"
        ).fetchall()
        if not rows:
            return []
        # build matrix
        dims = {r["dim"] for r in rows}
        if len(dims) != 1:
            raise RuntimeError(f"inconsistent embedding dimensions in store: {dims}")
        dim = dims.pop()
        if dim != query_emb.shape[0]:
            raise RuntimeError(
                f"query dim {query_emb.shape[0]} != stored dim {dim}. re-ingest the corpus."
            )
        mat = np.stack([_blob_to_vec(r["embedding"], dim) for r in rows], axis=0)
        # cosine via dot of normalised vectors
        q = query_emb / (np.linalg.norm(query_emb) + 1e-12)
        m_norms = np.linalg.norm(mat, axis=1, keepdims=True) + 1e-12
        m = mat / m_norms
        scores = m @ q  # [n]
        order = np.argsort(-scores)[:k]
        out: list[RetrievedChunk] = []
        for idx in order:
            chunk = self._row_to_chunk(rows[int(idx)])
            out.append(RetrievedChunk(chunk=chunk, vector_score=float(scores[int(idx)])))
        return out

    @staticmethod
    def _fts_query(q: str) -> str:
        # Sanitise: split into terms, escape FTS5 punctuation, OR them together.
        import re
        terms = re.findall(r"[A-Za-z0-9]{2,}", q)
        if not terms:
            return '""'
        return " OR ".join(f'"{t}"' for t in terms)

    def bm25_search(self, query: str, k: int) -> list[RetrievedChunk]:
        fts_q = self._fts_query(query)
        rows = self.conn.execute(
            """
            SELECT c.chunk_id, c.doc_id, c.section_ref, c.text, c.tokens, c.metadata,
                   bm25(chunks_fts) AS score
            FROM chunks_fts
            JOIN chunks c ON c.chunk_id = chunks_fts.chunk_id
            WHERE chunks_fts MATCH ?
            ORDER BY score
            LIMIT ?
            """,
            (fts_q, k),
        ).fetchall()
        out: list[RetrievedChunk] = []
        for r in rows:
            chunk = Chunk(
                chunk_id=r["chunk_id"],
                doc_id=r["doc_id"],
                section_ref=r["section_ref"],
                text=r["text"],
                tokens=r["tokens"],
                metadata=DocMetadata(**json.loads(r["metadata"])),
            )
            # sqlite bm25 returns lower=better; flip so higher=better for fusion logging
            out.append(RetrievedChunk(chunk=chunk, bm25_score=-float(r["score"])))
        return out


class PostgresStore(VectorStore):
    """pgvector + tsvector backend. Optional — used only if SUPABASE_DB_URL is set."""

    def __init__(self, dsn: str, dim: int):
        import psycopg
        from pgvector.psycopg import register_vector
        self.dim = dim
        self.conn = psycopg.connect(dsn, autocommit=True)
        register_vector(self.conn)
        self._init_schema()

    def _init_schema(self):
        with self.conn.cursor() as c:
            c.execute("CREATE EXTENSION IF NOT EXISTS vector;")
            c.execute(
                f"""
                CREATE TABLE IF NOT EXISTS chunks (
                  chunk_id TEXT PRIMARY KEY,
                  doc_id TEXT NOT NULL,
                  section_ref TEXT NOT NULL,
                  text TEXT NOT NULL,
                  tokens INTEGER NOT NULL,
                  metadata JSONB NOT NULL,
                  embedding VECTOR({self.dim}) NOT NULL,
                  text_search TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', text)) STORED
                );
                """
            )
            c.execute("CREATE INDEX IF NOT EXISTS idx_chunks_text_search ON chunks USING gin(text_search);")
            c.execute(
                "CREATE INDEX IF NOT EXISTS idx_chunks_emb ON chunks USING ivfflat (embedding vector_cosine_ops);"
            )

    def count(self) -> int:
        with self.conn.cursor() as c:
            c.execute("SELECT COUNT(*) FROM chunks;")
            return c.fetchone()[0]

    def upsert_chunks(self, chunks: list[Chunk], embeddings: np.ndarray) -> None:
        with self.conn.cursor() as c:
            for chunk, emb in zip(chunks, embeddings):
                c.execute(
                    """
                    INSERT INTO chunks (chunk_id, doc_id, section_ref, text, tokens, metadata, embedding)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (chunk_id) DO UPDATE SET
                      doc_id=EXCLUDED.doc_id,
                      section_ref=EXCLUDED.section_ref,
                      text=EXCLUDED.text,
                      tokens=EXCLUDED.tokens,
                      metadata=EXCLUDED.metadata,
                      embedding=EXCLUDED.embedding;
                    """,
                    (
                        chunk.chunk_id,
                        chunk.doc_id,
                        chunk.section_ref,
                        chunk.text,
                        chunk.tokens,
                        json.dumps(chunk.metadata.__dict__),
                        emb.tolist(),
                    ),
                )

    def get_chunk(self, chunk_id: str) -> Optional[Chunk]:
        with self.conn.cursor() as c:
            c.execute(
                "SELECT chunk_id, doc_id, section_ref, text, tokens, metadata FROM chunks WHERE chunk_id=%s",
                (chunk_id,),
            )
            row = c.fetchone()
            if not row:
                return None
            return Chunk(
                chunk_id=row[0], doc_id=row[1], section_ref=row[2], text=row[3], tokens=row[4],
                metadata=DocMetadata(**(row[5] if isinstance(row[5], dict) else json.loads(row[5]))),
            )

    def vector_search(self, query_emb: np.ndarray, k: int) -> list[RetrievedChunk]:
        with self.conn.cursor() as c:
            c.execute(
                """
                SELECT chunk_id, doc_id, section_ref, text, tokens, metadata,
                       1 - (embedding <=> %s::vector) AS score
                FROM chunks
                ORDER BY embedding <=> %s::vector
                LIMIT %s;
                """,
                (query_emb.tolist(), query_emb.tolist(), k),
            )
            out: list[RetrievedChunk] = []
            for row in c.fetchall():
                meta = row[5] if isinstance(row[5], dict) else json.loads(row[5])
                chunk = Chunk(
                    chunk_id=row[0], doc_id=row[1], section_ref=row[2], text=row[3], tokens=row[4],
                    metadata=DocMetadata(**meta),
                )
                out.append(RetrievedChunk(chunk=chunk, vector_score=float(row[6])))
            return out

    def bm25_search(self, query: str, k: int) -> list[RetrievedChunk]:
        with self.conn.cursor() as c:
            c.execute(
                """
                SELECT chunk_id, doc_id, section_ref, text, tokens, metadata,
                       ts_rank_cd(text_search, plainto_tsquery('english', %s)) AS score
                FROM chunks
                WHERE text_search @@ plainto_tsquery('english', %s)
                ORDER BY score DESC
                LIMIT %s;
                """,
                (query, query, k),
            )
            out: list[RetrievedChunk] = []
            for row in c.fetchall():
                meta = row[5] if isinstance(row[5], dict) else json.loads(row[5])
                chunk = Chunk(
                    chunk_id=row[0], doc_id=row[1], section_ref=row[2], text=row[3], tokens=row[4],
                    metadata=DocMetadata(**meta),
                )
                out.append(RetrievedChunk(chunk=chunk, bm25_score=float(row[6])))
            return out


_singleton: VectorStore | None = None


def get_store(config: Config = CONFIG, dim: Optional[int] = None) -> VectorStore:
    global _singleton
    if _singleton is not None:
        return _singleton
    actual_dim = dim or config.embedding_dim
    if config.storage_backend == "postgres" and config.supabase_db_url:
        _singleton = PostgresStore(config.supabase_db_url, actual_dim)
    else:
        _singleton = SqliteStore(config.sqlite_path, actual_dim)
    return _singleton
