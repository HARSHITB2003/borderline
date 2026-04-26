'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { checkApiReachable, streamQuery, type PipelineResult, type StageEvent, type SourceCard } from '@/lib/api';
import { CitedAnswer } from '@/components/CitedAnswer';
import { SourceCardView } from '@/components/SourceCard';
import { RetrievalTrace } from '@/components/RetrievalTrace';
import { PipelineProgress, type StageState } from '@/components/PipelineProgress';

type View = 'idle' | 'running' | 'done' | 'error';

const INITIAL_STAGES: StageState[] = [
  { key: 'retrieval', label: 'retrieving rules', sub: 'BM25 + vector search', status: 'pending' },
  { key: 'rerank', label: 'reranking top candidates', sub: 'cross-encoder', status: 'pending' },
  { key: 'synthesis', label: 'composing answer', sub: 'with citations', status: 'pending' },
];

export default function Home() {
  const [question, setQuestion] = useState('');
  const [view, setView] = useState<View>('idle');
  const [stages, setStages] = useState<StageState[]>(INITIAL_STAGES);
  const [result, setResult] = useState<PipelineResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hoveredCitation, setHoveredCitation] = useState<number | null>(null);
  const [apiReachable, setApiReachable] = useState<boolean | null>(null);

  // ESC clears the result and returns to idle (the empty state).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') reset();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  useEffect(() => {
    checkApiReachable().then(setApiReachable);
  }, []);

  function reset() {
    setView('idle');
    setStages(INITIAL_STAGES);
    setResult(null);
    setError(null);
    setHoveredCitation(null);
  }

  async function submit(q: string) {
    if (!q.trim()) return;
    setQuestion(q.trim());
    setResult(null);
    setError(null);
    setStages(INITIAL_STAGES.map((s) => ({ ...s, status: 'pending' })));
    setView('running');

    await streamQuery(
      q.trim(),
      (e: StageEvent) => {
        setStages((prev) =>
          prev.map((s) =>
            s.key === e.stage
              ? { ...s, status: e.status === 'started' ? 'running' : 'done', ms: e.ms }
              : s,
          ),
        );
      },
      (r: PipelineResult) => {
        setResult(r);
        setView('done');
      },
      (msg: string) => {
        setError(msg);
        setView('error');
      },
    );
  }

  return (
    <main className="page">
      {view === 'running' && <ProgressBar />}

      <div className="container">
        {apiReachable === false && <ApiOfflineBanner />}

        <header className="header">
          <h1 className="title serif">borderline.</h1>
          <Link href="/about" className="how-link mono">how this works</Link>
        </header>

        <Ask
          onSubmit={submit}
          disabled={view === 'running' || apiReachable === false}
          showExamples={view === 'idle'}
        />

        {(view === 'running' || view === 'done' || view === 'error') && (
          <>
            <hr className="divider" />
            <section className="question-display">
              <div className="section-label">question</div>
              <p className="question-text serif">{question}</p>
            </section>

            <hr className="divider" />

            <section className="answer-section">
              <div className="section-label">answer</div>
              {view === 'running' && (
                <PipelineProgress stages={stages} />
              )}
              {view === 'error' && (
                <p className="error-text mono">error: {error}</p>
              )}
              {view === 'done' && result && (
                <CitedAnswer
                  text={result.answer}
                  refused={result.refused}
                  cards={result.cited}
                  hoveredCitation={hoveredCitation}
                  onHoverCitation={setHoveredCitation}
                />
              )}
            </section>

            {view === 'done' && result && result.cited.length > 0 && (
              <>
                <hr className="divider" />
                <section className="sources-section">
                  <div className="section-label">sources</div>
                  <div className="sources-list">
                    {result.cited.map((card: SourceCard) => (
                      <SourceCardView
                        key={card.chunk_id}
                        card={card}
                        highlighted={hoveredCitation === card.n}
                        onHover={() => setHoveredCitation(card.n)}
                        onLeave={() => setHoveredCitation(null)}
                      />
                    ))}
                  </div>
                </section>
              </>
            )}

            {view === 'done' && result && (
              <>
                <hr className="divider" />
                <RetrievalTrace result={result} />
              </>
            )}

            {view === 'done' && (
              <div className="reset-link mono">
                <button onClick={reset} className="link-button">ask another question</button>
                <span className="esc-hint"> (or press esc)</span>
              </div>
            )}
          </>
        )}

        <Footer />
      </div>

      <style jsx>{`
        .page {
          min-height: 100vh;
          background: var(--paper);
        }
        .container {
          max-width: 720px;
          margin: 0 auto;
          padding: 100px 28px 80px 28px;
        }
        .header {
          display: flex;
          justify-content: space-between;
          align-items: baseline;
          margin-bottom: 56px;
        }
        .title {
          font-family: var(--font-serif);
          font-weight: 400;
          font-size: 56px;
          color: var(--ink);
          letter-spacing: -0.01em;
          line-height: 1;
          margin: 0;
        }
        :global(.how-link) {
          font-size: 11px;
          letter-spacing: 0.12em;
          text-transform: lowercase;
          color: var(--pencil);
          border-bottom: 1px solid var(--linen);
        }
        :global(.how-link:hover) {
          color: var(--crown);
          border-bottom-color: var(--crown);
          background: transparent;
        }
        .question-display {
          margin: 8px 0;
        }
        .question-text {
          font-family: var(--font-serif);
          font-size: 24px;
          line-height: 1.5;
          color: var(--ink);
          margin: 12px 0 0 0;
        }
        .answer-section, .sources-section {
          margin: 8px 0;
        }
        .sources-list {
          display: flex;
          flex-direction: column;
          gap: 24px;
          margin-top: 18px;
        }
        .error-text {
          color: var(--refusal);
          font-size: 13px;
          margin-top: 16px;
        }
        .reset-link {
          margin-top: 56px;
          font-size: 11px;
          color: var(--pencil);
          letter-spacing: 0.05em;
        }
        .link-button {
          background: none;
          border: none;
          padding: 0;
          font: inherit;
          color: var(--crown);
          border-bottom: 1px solid var(--crown);
          cursor: pointer;
        }
        .esc-hint {
          color: var(--faded);
        }
      `}</style>
    </main>
  );
}

function Ask({
  onSubmit,
  disabled,
  showExamples,
}: {
  onSubmit: (q: string) => void;
  disabled: boolean;
  showExamples: boolean;
}) {
  const [value, setValue] = useState('');
  function go(e?: React.FormEvent) {
    e?.preventDefault();
    onSubmit(value);
  }
  function pick(q: string) {
    setValue(q);
    onSubmit(q);
  }
  return (
    <section className="ask">
      <p className="lede serif">
        a source-grounded reference for UK immigration rules.
      </p>
      <form onSubmit={go} className="ask-form">
        <input
          autoFocus
          disabled={disabled}
          placeholder="ask a question..."
          value={value}
          onChange={(e) => setValue(e.target.value)}
          className="ask-input serif"
        />
      </form>

      {showExamples && (
        <div className="examples">
          <hr className="divider" />
          <div className="examples-block">
            <p className="examples-label mono">examples this can answer well</p>
            <ul className="examples-list">
              <li>
                <button className="example" onClick={() => pick('what changed in the skilled worker visa salary rules in april 2026?')}>
                  what changed in the skilled worker visa salary rules in april 2026?
                </button>
              </li>
              <li>
                <button className="example" onClick={() => pick('am I eligible for the graduate visa if my MSc finished in september 2026?')}>
                  am I eligible for the graduate visa if my MSc finished in september 2026?
                </button>
              </li>
              <li>
                <button className="example" onClick={() => pick('what does paragraph 322(1A) actually require?')}>
                  what does paragraph 322(1A) actually require?
                </button>
              </li>
            </ul>
          </div>
          <div className="examples-block">
            <p className="examples-label mono">examples this cannot answer</p>
            <ul className="examples-list muted">
              <li>will I get my visa? (this is a prediction, not a rule)</li>
              <li>should I apply now or wait? (this is advice, not a rule)</li>
              <li>what is your opinion on... (no opinions are stored here)</li>
            </ul>
          </div>
          <hr className="divider" />
          <p className="caveat serif">
            <span className="caveat-label mono">a note about what this is.</span>{' '}
            borderline retrieves the actual rules and case law that govern UK immigration and grounds every answer in those sources. it is not legal advice. for advice specific to your case, consult an OISC-regulated adviser.
          </p>
        </div>
      )}

      <style jsx>{`
        .ask {
          margin-bottom: 8px;
        }
        .lede {
          font-family: var(--font-serif);
          font-size: 20px;
          color: var(--graphite);
          line-height: 1.5;
          margin: 0 0 40px 0;
          max-width: 480px;
        }
        .ask-form {
          margin-bottom: 8px;
        }
        .ask-input {
          width: 100%;
          font-family: var(--font-serif);
          font-size: 22px;
          color: var(--ink);
          background: transparent;
          border: none;
          border-bottom: 1px solid var(--crown);
          padding: 12px 0;
          outline: none;
          line-height: 1.4;
        }
        .ask-input::placeholder {
          color: var(--faded);
          font-style: italic;
        }
        .ask-input:disabled {
          color: var(--pencil);
          border-bottom-color: var(--linen);
        }
        .examples {
          margin-top: 8px;
        }
        .examples-block {
          margin: 28px 0;
        }
        .examples-label {
          font-size: 11px;
          letter-spacing: 0.15em;
          text-transform: uppercase;
          color: var(--pencil);
          margin: 0 0 12px 0;
        }
        .examples-list {
          list-style: none;
          padding: 0;
          margin: 0;
          display: flex;
          flex-direction: column;
          gap: 6px;
        }
        .examples-list.muted li {
          font-family: var(--font-serif);
          font-size: 15px;
          color: var(--pencil);
          padding: 4px 0;
          padding-left: 18px;
          position: relative;
        }
        .examples-list.muted li::before {
          content: '·';
          position: absolute;
          left: 0;
          color: var(--faded);
        }
        .example {
          background: none;
          border: none;
          padding: 4px 0 4px 18px;
          font-family: var(--font-serif);
          font-size: 15px;
          color: var(--graphite);
          text-align: left;
          cursor: pointer;
          line-height: 1.4;
          position: relative;
          width: 100%;
        }
        .example::before {
          content: '·';
          position: absolute;
          left: 0;
          color: var(--crown);
        }
        .example:hover {
          color: var(--crown);
        }
        .caveat {
          font-family: var(--font-serif);
          font-size: 14px;
          color: var(--pencil);
          line-height: 1.6;
          margin: 0;
        }
        .caveat-label {
          color: var(--graphite);
          font-size: 10px;
          letter-spacing: 0.12em;
          text-transform: uppercase;
        }
      `}</style>
    </section>
  );
}

function Footer() {
  return (
    <>
      <hr className="divider" style={{ marginTop: 80 }} />
      <p className="footer mono">
        borderline is a source-grounded retrieval system for UK immigration rules. it is not legal advice. for advice specific to your case, contact an OISC-regulated immigration adviser. the corpus, pipeline, and evaluation methodology are open source.
      </p>
      <style jsx>{`
        .footer {
          font-family: var(--font-mono);
          font-size: 11px;
          color: var(--pencil);
          line-height: 1.7;
          margin: 0;
          max-width: 600px;
        }
      `}</style>
    </>
  );
}

function ApiOfflineBanner() {
  return (
    <div className="banner">
      <div className="banner-label mono">retrieval api offline</div>
      <p className="banner-text serif">
        the python pipeline (FastAPI + sentence-transformers + sqlite) does not fit on vercel's serverless runtime, so this deployed frontend cannot reach a live retrieval backend. to run the full pipeline locally — including hybrid retrieval, cross-encoder reranking, and groq/anthropic synthesis — clone the repo and run <code>scripts/dev.sh</code>. the corpus, pipeline source, and a 50-question evaluation set are all in the repo.
      </p>
      <p className="banner-link mono">
        <a href="https://github.com/HARSHITB2003/borderline" target="_blank" rel="noreferrer">github.com/HARSHITB2003/borderline →</a>
      </p>
      <style jsx>{`
        .banner {
          background: var(--cream);
          border-left: 2px solid var(--refusal);
          padding: 18px 22px;
          margin-bottom: 56px;
        }
        .banner-label {
          font-family: var(--font-mono);
          font-size: 11px;
          letter-spacing: 0.15em;
          text-transform: uppercase;
          color: var(--refusal);
          margin-bottom: 10px;
        }
        .banner-text {
          font-family: var(--font-serif);
          font-size: 15px;
          color: var(--graphite);
          line-height: 1.65;
          margin: 0 0 10px 0;
        }
        .banner-text code {
          font-family: var(--font-mono);
          font-size: 13px;
          background: var(--paper);
          padding: 1px 6px;
          color: var(--ink);
        }
        .banner-link a {
          color: var(--crown);
          font-size: 11px;
          letter-spacing: 0.05em;
          border-bottom: 1px solid var(--crown);
        }
      `}</style>
    </div>
  );
}

function ProgressBar() {
  return (
    <div className="bar">
      <style jsx>{`
        .bar {
          position: fixed;
          top: 0;
          left: 0;
          right: 0;
          height: 2px;
          background: linear-gradient(90deg, var(--crown), var(--crown-soft), var(--crown));
          background-size: 200% 100%;
          animation: slide 1.6s linear infinite;
          z-index: 50;
        }
        @keyframes slide {
          0% { background-position: 200% 0; }
          100% { background-position: -200% 0; }
        }
      `}</style>
    </div>
  );
}
