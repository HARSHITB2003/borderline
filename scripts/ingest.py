"""Build the index: chunk every parsed document, embed, and write to the store.

Run once after editing the corpus:
    python scripts/ingest.py

Idempotent — re-runs upsert by chunk_id, so editing a single .md and re-running
will refresh just the changed chunks (others get re-embedded too, but that's
cheap on the local model and seed-corpus size).
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.chunking import chunk_corpus  # noqa: E402
from pipeline.embedding import get_embedder  # noqa: E402
from pipeline.ingestion import load_parsed_corpus  # noqa: E402
from pipeline.storage import get_store  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("borderline.ingest")


def main() -> None:
    parsed = load_parsed_corpus()
    log.info("parsed %d documents", len(parsed))

    chunks = chunk_corpus(parsed)
    log.info("chunked into %d chunks", len(chunks))

    embedder = get_embedder()
    log.info("embedder: provider=%s model=%s dim=%d", embedder.mode, embedder.model_name, embedder.dim)

    texts = [c.text for c in chunks]
    embeddings = embedder.embed_batch(texts)
    # ensure store is sized to the actual embedder dim
    store = get_store(dim=embeddings.shape[1])
    log.info("storage backend ready: %s", type(store).__name__)

    store.upsert_chunks(chunks, embeddings)
    log.info("indexed %d chunks (store reports %d)", len(chunks), store.count())


if __name__ == "__main__":
    main()
