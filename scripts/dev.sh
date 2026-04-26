#!/usr/bin/env bash
# convenience: run ingestion (if needed) then start the API.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f .borderline.sqlite ]; then
  echo "[borderline] no index yet — running ingestion"
  python scripts/ingest.py
fi

echo "[borderline] starting API on :8000"
exec python -m uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
