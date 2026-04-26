'use client';

import { useEffect, useState } from 'react';
import { getAbout, getCorpusStats, type AboutInfo, type CorpusStats } from '@/lib/api';

export function AboutLive() {
  const [about, setAbout] = useState<AboutInfo | null>(null);
  const [stats, setStats] = useState<CorpusStats | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([getAbout(), getCorpusStats()])
      .then(([a, s]) => {
        setAbout(a);
        setStats(s);
      })
      .catch((e) => setErr(String(e)));
  }, []);

  if (err) {
    return <p className="muted mono">live config unavailable (start the api to populate). {err}</p>;
  }
  if (!about || !stats) {
    return <p className="muted mono">loading live config…</p>;
  }

  return (
    <div className="live">
      <p className="serif">
        the live index contains <strong>{stats.documents}</strong> source documents and <strong>{stats.chunks_indexed}</strong> chunks. all sources are public, authoritative, and dated. all are licensed under the open government licence or are otherwise publicly available.
      </p>
      <dl className="kv mono">
        <div><dt>synthesis</dt><dd>{about.synthesis_provider} · {about.synthesis_model} {about.synthesis_configured ? '' : '(api key not set — running in skeleton mode)'}</dd></div>
        <div><dt>embeddings</dt><dd>{about.embedding_provider} · {about.embedding_model}</dd></div>
        <div><dt>reranker</dt><dd>{about.rerank_provider} · {about.rerank_model}</dd></div>
        <div><dt>storage</dt><dd>{about.storage_backend}</dd></div>
        <div><dt>refusal threshold</dt><dd>{about.refusal_threshold} (max reranker score)</dd></div>
        <div><dt>top-k retrieve / rerank / context</dt><dd>{about.top_k_retrieve} / {about.top_k_rerank} / {about.top_k_context}</dd></div>
      </dl>

      <style jsx>{`
        .live { margin-bottom: 16px; }
        .muted {
          color: var(--pencil);
          font-size: 12px;
          font-family: var(--font-mono);
        }
        .kv {
          display: flex;
          flex-direction: column;
          gap: 4px;
          font-family: var(--font-mono);
          font-size: 12px;
          color: var(--graphite);
          background: var(--cream);
          padding: 14px 18px;
          margin: 18px 0 0 0;
        }
        .kv > div {
          display: grid;
          grid-template-columns: 240px 1fr;
          gap: 12px;
          line-height: 1.6;
        }
        dt { color: var(--faded); }
        dd { margin: 0; color: var(--pencil); }
      `}</style>
    </div>
  );
}
