'use client';

import { useState } from 'react';
import type { PipelineResult } from '@/lib/api';

export function RetrievalTrace({ result }: { result: PipelineResult }) {
  const [open, setOpen] = useState(false);
  const t = result.trace;
  const meta = result.pipeline_meta;
  const syn = result.synthesis_meta;
  const timings = result.timings_ms;

  return (
    <section className="trace-section">
      <button className="trace-toggle mono" onClick={() => setOpen((v) => !v)} aria-expanded={open}>
        <span>retrieval trace</span>
        <span className="caret">[{open ? 'click to collapse' : 'click to expand'}]</span>
      </button>

      {open && (
        <div className="trace mono">
          <div className="block">
            <div className="block-h">query</div>
            <div className="block-b">"{result.question}"</div>
          </div>

          <div className="block">
            <div className="block-h">stage 1: BM25 keyword search ({t.bm25_count ?? 0} retrieved)</div>
            <ul className="rows">
              {(t.bm25_top || []).map((row, i) => (
                <li key={`bm25-${i}`}>
                  <span className="metric">[BM25={row.score?.toFixed(3) ?? '0.000'}]</span>
                  <span className="ref">{row.section_ref}</span>
                  <span className="cid">{row.chunk_id}</span>
                </li>
              ))}
              {(t.bm25_top?.length ?? 0) === 0 && <li className="empty">no BM25 hits</li>}
            </ul>
          </div>

          <div className="block">
            <div className="block-h">
              stage 2: vector similarity ({meta.embedding_provider}/{meta.embedding_model}) — {t.vector_count ?? 0} retrieved
            </div>
            <ul className="rows">
              {(t.vector_top || []).map((row, i) => (
                <li key={`vec-${i}`}>
                  <span className="metric">[cos={row.score?.toFixed(3) ?? '0.000'}]</span>
                  <span className="ref">{row.section_ref}</span>
                  <span className="cid">{row.chunk_id}</span>
                </li>
              ))}
              {(t.vector_top?.length ?? 0) === 0 && <li className="empty">no vector hits</li>}
            </ul>
          </div>

          <div className="block">
            <div className="block-h">stage 3: reciprocal rank fusion (k=60)</div>
            <ul className="rows">
              {(t.rrf_top || []).slice(0, 8).map((row, i) => (
                <li key={`rrf-${i}`}>
                  <span className="metric">[rrf={row.score?.toFixed(4) ?? '0.0000'}]</span>
                  <span className="ref">{row.section_ref}</span>
                  <span className="cid">{row.chunk_id}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="block">
            <div className="block-h">
              stage 4: cross-encoder reranking ({meta.rerank_provider}/{meta.rerank_model}) — top {meta.top_k_rerank}
            </div>
            <ul className="rows">
              {result.all_top_chunks.slice(0, meta.top_k_rerank).map((c, i) => (
                <li key={`rr-${i}`}>
                  <span className="metric">[rerank={c.rerank_score?.toFixed(3) ?? '0.000'}]</span>
                  <span className="ref">{c.section_ref}</span>
                  <span className="cid">{c.chunk_id}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="block">
            <div className="block-h">
              stage 5: synthesis ({syn.model})
            </div>
            <div className="kv">
              <div><span className="k">context chunks:</span> {meta.top_k_context}</div>
              <div><span className="k">refusal threshold:</span> {result.refusal_threshold} (max reranker score)</div>
              <div>
                <span className="k">result:</span>{' '}
                {meta.refusal_triggered
                  ? <span className="refused">refused (max {meta.max_rerank_score} &lt; {result.refusal_threshold})</span>
                  : <span className="ok">synthesised (max {meta.max_rerank_score} ≥ {result.refusal_threshold})</span>}
              </div>
              {syn.input_tokens > 0 && (
                <div><span className="k">tokens:</span> {syn.input_tokens} in / {syn.output_tokens} out</div>
              )}
            </div>
          </div>

          <div className="divider-thin" />

          <div className="block">
            <div className="block-h">timings</div>
            <div className="kv">
              <div><span className="k">retrieval (parallel BM25 + vector + RRF):</span> {timings.retrieval ?? 0} ms</div>
              <div><span className="k">reranking:</span> {timings.rerank ?? 0} ms</div>
              <div><span className="k">synthesis:</span> {timings.synthesis ?? 0} ms</div>
              <div><span className="k">total:</span> {timings.total ?? 0} ms</div>
            </div>
          </div>

          {result.notes.length > 0 && (
            <div className="block">
              <div className="block-h">notes</div>
              <ul className="rows">
                {result.notes.map((n, i) => <li key={i} className="note">· {n}</li>)}
              </ul>
            </div>
          )}
        </div>
      )}

      <style jsx>{`
        .trace-section { margin: 24px 0 0 0; }
        .trace-toggle {
          background: none;
          border: none;
          font-family: var(--font-mono);
          font-size: 11px;
          letter-spacing: 0.15em;
          text-transform: uppercase;
          color: var(--pencil);
          cursor: pointer;
          padding: 8px 0;
          display: flex;
          gap: 16px;
          align-items: center;
        }
        .trace-toggle:hover { color: var(--crown); }
        .caret { color: var(--faded); font-size: 10px; letter-spacing: 0.1em; text-transform: lowercase; }
        .trace {
          margin-top: 24px;
          background: var(--cream);
          padding: 20px 24px;
          font-family: var(--font-mono);
          font-size: 12px;
          color: var(--graphite);
          line-height: 1.7;
          background-image: linear-gradient(var(--watermark), var(--watermark));
        }
        .block { margin-bottom: 18px; }
        .block-h {
          color: var(--ink);
          font-size: 11px;
          letter-spacing: 0.05em;
          text-transform: lowercase;
          margin-bottom: 6px;
        }
        .block-b { color: var(--graphite); }
        .rows {
          list-style: none;
          padding: 0;
          margin: 0;
          display: flex;
          flex-direction: column;
          gap: 2px;
        }
        .rows li {
          display: grid;
          grid-template-columns: 110px 1fr 1fr;
          gap: 12px;
          color: var(--pencil);
        }
        .rows li.empty,
        .rows li.note {
          color: var(--faded);
          grid-template-columns: 1fr;
        }
        .metric { color: var(--crown); }
        .ref { color: var(--graphite); }
        .cid { color: var(--faded); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .kv > div { color: var(--pencil); }
        .k { color: var(--faded); margin-right: 8px; }
        .ok { color: var(--confidence); }
        .refused { color: var(--refusal); }
        .divider-thin {
          border-top: 1px dashed var(--linen);
          margin: 16px 0;
        }
      `}</style>
    </section>
  );
}
