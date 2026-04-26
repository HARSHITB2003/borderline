"""Evaluation runner for Borderline.

Computes three metrics on the eval set in eval/eval_set.json:

  - retrieval_recall_at_5: did at least one expected chunk appear in the top 5
    reranked candidates?
  - faithfulness: do the answer's claims trace back to the cited sources?
    Approximated by checking that every cited chunk_id is one we actually
    retrieved (i.e. no fabricated citations) AND that all `answer_must_contain`
    substrings are present in the answer.
  - refusal_accuracy: did the system correctly refuse on `should_refuse=true`
    items, and correctly NOT refuse on `should_refuse=false` items?

Honest evaluation is the integrity move. Output is written to
eval/results/<timestamp>.json. The latest also writes to eval/results/latest.json.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.config import EVAL_DIR  # noqa: E402
from pipeline.pipeline import run_pipeline  # noqa: E402

logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("borderline.eval")


def _hit(expected: list[str], retrieved_ids: list[str]) -> bool:
    """Allow doc-level OR chunk-level hits: 'doc-id' matches 'doc-id::section'."""
    if not expected:
        return True
    retrieved_set = set(retrieved_ids)
    for exp in expected:
        if exp in retrieved_set:
            return True
        # also accept if any retrieved chunk starts with the expected doc_id
        if any(rid.startswith(exp) for rid in retrieved_ids):
            return True
    return False


async def evaluate_one(item: dict) -> dict:
    t0 = time.perf_counter()
    result = await run_pipeline(item["question"])
    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    top5_ids = [c["chunk_id"] for c in result.all_top_chunks[:5]]
    top10_ids = [c["chunk_id"] for c in result.all_top_chunks[:10]]
    cited_ids = [c["chunk_id"] for c in result.cited]

    recall5 = _hit(item["expected_chunks"], top5_ids) if not item["should_refuse"] else None
    recall10 = _hit(item["expected_chunks"], top10_ids) if not item["should_refuse"] else None

    answer = result.answer.lower()
    must_contain_hits = [s.lower() in answer for s in item["answer_must_contain"]]
    must_contain_pass = all(must_contain_hits) if item["answer_must_contain"] else True

    must_not_contain_hits = [s.lower() in answer for s in item["answer_must_not_contain"]]
    must_not_contain_pass = not any(must_not_contain_hits)

    cited_set = set(cited_ids)
    retrieved_set = set(c["chunk_id"] for c in result.all_top_chunks)
    citations_in_retrieval = (cited_set <= retrieved_set) if cited_set else True

    faithfulness_pass = (
        must_contain_pass and must_not_contain_pass and citations_in_retrieval
    ) if not item["should_refuse"] else None

    refusal_correct = result.refused == item["should_refuse"]

    return {
        "id": item["id"],
        "question": item["question"],
        "should_refuse": item["should_refuse"],
        "refused": result.refused,
        "refusal_correct": refusal_correct,
        "recall_at_5": recall5,
        "recall_at_10": recall10,
        "must_contain_pass": must_contain_pass,
        "must_not_contain_pass": must_not_contain_pass,
        "citations_in_retrieval": citations_in_retrieval,
        "faithfulness_pass": faithfulness_pass,
        "max_rerank_score": result.pipeline_meta.get("max_rerank_score"),
        "top5_chunk_ids": top5_ids,
        "expected_chunks": item["expected_chunks"],
        "elapsed_ms": elapsed_ms,
        "answer_excerpt": result.answer[:240],
        "notes": result.notes,
    }


def aggregate(per_item: list[dict]) -> dict:
    answerable = [r for r in per_item if not r["should_refuse"]]
    refuse_items = [r for r in per_item if r["should_refuse"]]

    def frac(xs: list, key: str) -> float:
        vals = [bool(x[key]) for x in xs if x[key] is not None]
        return round(sum(vals) / len(vals), 3) if vals else 0.0

    out = {
        "n_total": len(per_item),
        "n_answerable": len(answerable),
        "n_should_refuse": len(refuse_items),
        "retrieval_recall_at_5": frac(answerable, "recall_at_5"),
        "retrieval_recall_at_10": frac(answerable, "recall_at_10"),
        "faithfulness": frac(answerable, "faithfulness_pass"),
        "refusal_accuracy_overall": round(
            sum(1 for r in per_item if r["refusal_correct"]) / max(1, len(per_item)), 3
        ),
        "refusal_accuracy_on_should_refuse": (
            round(sum(1 for r in refuse_items if r["refusal_correct"]) / max(1, len(refuse_items)), 3)
        ),
        "refusal_accuracy_on_answerable": (
            round(sum(1 for r in answerable if r["refusal_correct"]) / max(1, len(answerable)), 3)
        ),
        "median_latency_ms": int(
            sorted(r["elapsed_ms"] for r in per_item)[len(per_item) // 2]
        ) if per_item else 0,
    }
    return out


async def main(eval_set_path: Path, out_dir: Path, limit: int | None = None) -> None:
    items = json.loads(eval_set_path.read_text())
    if limit:
        items = items[:limit]

    results: list[dict] = []
    for i, item in enumerate(items, start=1):
        print(f"[{i:3}/{len(items)}] {item['id']:14s} {item['question'][:60]}...")
        try:
            r = await evaluate_one(item)
        except Exception as e:
            log.exception("eval failed for %s", item["id"])
            r = {"id": item["id"], "error": str(e)}
        results.append(r)

    summary = aggregate([r for r in results if "error" not in r])
    payload = {
        "ran_at": int(time.time()),
        "summary": summary,
        "items": results,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out_path = out_dir / f"{stamp}.json"
    out_path.write_text(json.dumps(payload, indent=2))
    (out_dir / "latest.json").write_text(json.dumps(payload, indent=2))

    print()
    print("=" * 60)
    print(f"Borderline eval — {summary['n_total']} questions")
    print("=" * 60)
    print(f"  retrieval recall@5     : {summary['retrieval_recall_at_5']:.3f}  (target ≥ 0.85)")
    print(f"  retrieval recall@10    : {summary['retrieval_recall_at_10']:.3f}")
    print(f"  faithfulness           : {summary['faithfulness']:.3f}  (target ≥ 0.90)")
    print(f"  refusal accuracy       : {summary['refusal_accuracy_overall']:.3f}  (target ≥ 0.80)")
    print(f"    on should-refuse     : {summary['refusal_accuracy_on_should_refuse']:.3f}")
    print(f"    on answerable        : {summary['refusal_accuracy_on_answerable']:.3f}")
    print(f"  median latency         : {summary['median_latency_ms']} ms")
    print()
    print(f"results: {out_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="evaluate only first N items")
    ap.add_argument("--out", type=Path, default=EVAL_DIR / "results")
    ap.add_argument("--set", type=Path, default=EVAL_DIR / "eval_set.json")
    args = ap.parse_args()
    asyncio.run(main(args.set, args.out, args.limit))
