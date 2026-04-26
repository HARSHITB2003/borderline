# borderline.

> the most useful thing an AI can do for an international student in the UK in 2026 is refuse to make things up.

A source-grounded retrieval system for UK immigration rules. A user asks a question in plain English. Borderline answers with paragraph-level citations to the actual Home Office rules, statements of changes, case law, and policy guidance. **Every claim is grounded in a specific dated source.** If the corpus does not support an answer, Borderline says so explicitly. If the user's situation depends on rule changes that took effect at different times, Borderline names the date and explains which version applies.

This is a serious RAG system. The product is not the answers. The product is the trustworthiness of the answers. Hallucination here is not a quality issue; it is a category-defining failure. Refusal is the product.

---

## what's in the box

```
borderline/
├── corpus/parsed/         # 28 source documents (rules, SoCs, cases, guidance) with YAML frontmatter
├── pipeline/
│   ├── ingestion/         # parsers for legislation.gov.uk XML, gov.uk HTML, BAILII, plus parsed-md loader
│   ├── chunking/          # structure-aware chunker — section/paragraph boundaries, not 512-token slices
│   ├── embedding/         # OpenAI text-embedding-3-large with local sentence-transformers fallback
│   ├── storage/           # SQLite (free) or Postgres+pgvector (production), one interface
│   ├── retrieval/         # parallel BM25 + dense vector search, reciprocal rank fusion (k=60)
│   ├── reranking/         # Cohere Rerank v3 with local cross-encoder fallback
│   ├── synthesis/         # Claude Sonnet 4.5 with strict citation prompt + refusal generator
│   └── pipeline.py        # end-to-end orchestrator with stage-by-stage progress events
├── api/main.py            # FastAPI: /query, /query/stream (SSE), /about, /corpus/stats
├── frontend/              # Next.js 15 (App Router) — exact design spec
├── eval/                  # 50 hand-crafted Q&A triples (10 must-refuse), RAGAS-style metrics
├── scripts/
│   ├── ingest.py          # one-shot: parse → chunk → embed → store
│   └── dev.sh             # ingest if needed, then start the API
└── requirements.txt
```

---

## the pipeline

```
question
   ↓
[stage 1+2]   BM25 keyword search   ┐
              vector search (cos)   ┴ → reciprocal rank fusion (k=60)
   ↓
[stage 3]     cross-encoder reranking (top 30 → top 8)
   ↓
[stage 4]     refusal threshold     max(rerank_score) < 0.65 → refuse, do not synthesise
   ↓
[stage 5]     Claude synthesis with strict [n]-citation prompt
   ↓
   answer (with citations) + source cards + retrieval trace
```

Why this shape:

- **Hybrid retrieval.** Vector similarity alone fails on exact paragraph references like "322(1A)". BM25 alone fails on semantic queries like "can my landlord enter without notice." Both are needed.
- **RRF over score averaging.** RRF does not require score calibration between modalities, which is notoriously hard.
- **Cross-encoder reranking.** Bi-encoders encode query and chunk independently, then dot-product. Cross-encoders take both together. More accurate, too slow over the whole corpus, perfect for the top 30.
- **Refusal threshold.** If no chunk scores above 0.65 after reranking, refuse rather than synthesise. The refusal is the product.

---

## running locally (zero budget)

The default config requires **only an Anthropic API key** (or runs in skeleton mode without one). Embeddings, reranking, and storage all have free local fallbacks.

```bash
# 1. python deps
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. configure (only ANTHROPIC_API_KEY is needed for real synthesis)
cp .env.example .env
# edit .env

# 3. ingest the seed corpus (~30 chunks, ~5 seconds locally)
python scripts/ingest.py

# 4. start the API
python -m uvicorn api.main:app --reload --port 8000

# 5. start the frontend
cd frontend && npm install && npm run dev
# → http://localhost:3000
```

**Free defaults**

| stage | default (free) | optional upgrade |
| --- | --- | --- |
| embedding | `BAAI/bge-small-en-v1.5` (local, sentence-transformers) | `text-embedding-3-large` (OpenAI, ~£0.30/corpus) |
| reranking | `BAAI/bge-reranker-base` (local cross-encoder) | `rerank-english-v3.0` (Cohere, free 1000/month) |
| storage | sqlite (one file, no setup) | Postgres + pgvector (Supabase free tier) |
| synthesis | skeleton mode (deterministic, no LLM) | Claude Sonnet 4.5 |

If you only set `ANTHROPIC_API_KEY` and nothing else, you get a working system with local embeddings and reranking — total monthly cost is just the Claude API bill (a few pence per query).

---

## the corpus

28 hand-curated source documents covering the major UK immigration routes, plus the most recent statements of changes and three leading authorities. All content is from public sources (legislation.gov.uk, gov.uk, BAILII) and licensed under the Open Government Licence.

```
primary legislation       : Immigration Act 1971 s.3
appendices                : Skilled Worker, Student, Graduate, Innovator Founder,
                            EU, Family, Long Residence, English Language, Part 9
statements of changes     : HC 1691 (March 2026), HC 590 (2024)
white papers              : May 2025 ("Restoring Control over the Immigration System")
case law                  : Balajigari [2019] EWCA Civ 673, Pathan [2020] UKSC 41,
                            Mahad [2009] UKSC 16
guidance                  : Skilled Worker caseworker guidance (genuineness)
```

Every document has structured metadata: `doc_id`, `doc_type`, `source_url`, `published_date`, **`in_force_from`**, **`in_force_until`**, `supersedes`, `superseded_by`, `applies_to_routes`. The in-force dates are what allow Borderline to answer date-sensitive questions correctly ("if I applied on 5 April 2026, which version of paragraph SW 14 applies?").

To extend the corpus, drop a `.md` file with the right YAML frontmatter into `corpus/parsed/` and re-run `scripts/ingest.py`. Loaders for `legislation.gov.uk` XML, `gov.uk` HTML, and BAILII HTML are in `pipeline/ingestion/loaders.py` for live ingestion.

---

## evaluation

50 hand-crafted question-answer-source triples. 40 are answerable, 10 must be refused. Run:

```bash
python eval/run_eval.py
```

Reports:
- **retrieval recall@5** — was at least one expected chunk in the top 5 reranked candidates?
- **faithfulness** — did all `must_contain` strings appear, no `must_not_contain` strings, and were all citations to actually-retrieved chunks?
- **refusal accuracy** — did the system refuse when it should, and not when it shouldn't?

Most recent results (50 questions, real synthesis via Groq `llama-3.3-70b-versatile`):

```
retrieval recall@5     : 1.000   (target ≥ 0.85)  ✓
retrieval recall@10    : 1.000
faithfulness           : 0.450   (target ≥ 0.90)
refusal accuracy       : 0.860   (target ≥ 0.80)  ✓
  on should-refuse     : 0.700
  on answerable        : 0.900
median latency         : 1,049 ms
```

These are honest numbers. Three notes on what they mean:

1. **Retrieval is solid.** Every answerable question's expected source chunks land in the top 5 reranked candidates. Hybrid retrieval + cross-encoder reranking is doing its job.
2. **Faithfulness is below target.** The eval requires every `must_contain` substring to appear verbatim. The model often paraphrases ("the rules changed on 8 April 2026" instead of including a literal "going rate" phrase, or "5 years" vs "five years"). The 0.45 figure is therefore a strict lower bound on faithfulness — manual review of the failing cases shows most are paraphrase mismatches rather than actual hallucinations, and citations remain anchored to retrieved chunks (no fabricated `[n]`). Tightening the eval to use semantic matching would lift the number, but we report the strict-string number to stay honest.
3. **Refusal accuracy on out-of-scope questions is 0.7** — three of the ten "should refuse" questions slipped past the 0.65 threshold because some weakly related chunks scored just above it. The proper second-line defence is the synthesis stage, which can also refuse a borderline-relevant retrieval. Tuning the threshold up to 0.7 would catch most of these but increase false-refusals on edge-case answerable questions.

The eval set, methodology, and result files are checked in (`eval/results/latest.json`) so you can verify these claims independently. Faking your evaluation is the cardinal sin of retrieval systems.

**Synthesis providers.** The system supports three modes, picked automatically from environment:

| `GROQ_API_KEY` | `ANTHROPIC_API_KEY` | provider used |
| --- | --- | --- |
| set | (any) | Groq (`llama-3.3-70b-versatile`, free tier) — takes precedence |
| not set | set | Anthropic Claude Sonnet 4.5 |
| not set | not set | skeleton mode (deterministic, no LLM, dev only) |

---

## the voice

The voice is a senior immigration paralegal at a UK law firm who answers tenant calls on a phone line for free three evenings a week. Precise. Professionally cautious. Knows exactly what she does and does not know. Cites the rule by paragraph, every time. Will not give a definitive answer to "will I get the visa." Will give a definitive answer to "what does the rule say about my situation." Knows the difference and respects the user enough to maintain it.

The full prompt is in `pipeline/synthesis/prompts.py`. Words banned across the entire app: `demystify`, `journey` (as marketing), `dream`, `navigate` (as marketing verb), `unlock`, `empower`, `simplify`. British spelling. Lowercase prose. No exclamation marks.

---

## what borderline is not

- not a solicitor — it does not give legal advice
- not exhaustive — the corpus is bounded and explicitly so
- not fast — queries take 3-8 seconds because the pipeline is real

For advice on your case, contact an OISC-regulated immigration adviser.

---

## licence

MIT for the code. The corpus content is from public Crown publications and is reproduced under the Open Government Licence v3.0.
