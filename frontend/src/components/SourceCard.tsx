'use client';

import type { SourceCard } from '@/lib/api';

type Props = {
  card: SourceCard;
  highlighted: boolean;
  onHover: () => void;
  onLeave: () => void;
};

export function SourceCardView({ card, highlighted, onHover, onLeave }: Props) {
  const score = card.rerank_score;
  const confidence = score >= 0.85 ? 'high' : score >= 0.7 ? 'medium' : 'low';
  const supersededNote = card.superseded_by && card.superseded_by.length > 0
    ? `this provision was superseded by ${card.superseded_by.join(', ')}`
    : null;

  return (
    <article
      id={`source-${card.n}`}
      className={`card ${highlighted ? 'highlighted' : ''}`}
      onMouseEnter={onHover}
      onMouseLeave={onLeave}
    >
      <div className="num mono">[{card.n}]</div>
      <div className="body">
        <h3 className="title serif">{card.title}</h3>
        <div className="section mono">{card.section_ref}</div>
        <blockquote className="quote serif">{truncate(card.text, 600)}</blockquote>
        <dl className="meta mono">
          <div>
            <dt>source</dt>
            <dd>
              <a href={card.source_url} target="_blank" rel="noreferrer">{hostname(card.source_url)}</a>
              {card.published_date && <> · published {card.published_date}</>}
            </dd>
          </div>
          {card.in_force_from && (
            <div>
              <dt>in force</dt>
              <dd>
                from {card.in_force_from}
                {card.in_force_until && <> until {card.in_force_until}</>}
              </dd>
            </div>
          )}
          <div>
            <dt>retrieval score</dt>
            <dd>
              <span className={`score ${confidence}`}>{score.toFixed(2)}</span>
              <span className="conf-label"> ({confidence} confidence)</span>
            </dd>
          </div>
          {supersededNote && (
            <div>
              <dt>note</dt>
              <dd className="superseded-note">{supersededNote}</dd>
            </div>
          )}
        </dl>
      </div>

      <style jsx>{`
        .card {
          display: grid;
          grid-template-columns: 36px 1fr;
          gap: 12px;
          padding: 18px 18px 18px 14px;
          background: var(--cream);
          border-left: 1px solid var(--linen);
          transition: background 0.18s ease, border-left-color 0.18s ease;
        }
        .card.highlighted {
          background: var(--crown-soft);
          border-left-color: var(--crown);
        }
        .num {
          font-family: var(--font-mono);
          color: var(--crown);
          font-size: 13px;
          padding-top: 1px;
        }
        .body { min-width: 0; }
        .title {
          font-family: var(--font-serif);
          font-weight: 600;
          font-size: 16px;
          color: var(--ink);
          margin: 0 0 4px 0;
          line-height: 1.35;
        }
        .section {
          font-family: var(--font-mono);
          font-size: 11px;
          color: var(--pencil);
          letter-spacing: 0.05em;
          text-transform: lowercase;
          margin-bottom: 12px;
        }
        .quote {
          font-family: var(--font-serif);
          font-style: italic;
          font-size: 15px;
          color: var(--graphite);
          line-height: 1.6;
          border-left: 2px solid var(--linen);
          padding-left: 12px;
          margin: 0 0 14px 0;
        }
        .meta {
          font-family: var(--font-mono);
          font-size: 11px;
          color: var(--pencil);
          margin: 0;
          display: flex;
          flex-direction: column;
          gap: 2px;
        }
        .meta div {
          display: grid;
          grid-template-columns: 110px 1fr;
          gap: 12px;
          line-height: 1.6;
        }
        .meta dt {
          color: var(--faded);
          letter-spacing: 0.05em;
        }
        .meta dd {
          margin: 0;
          color: var(--pencil);
        }
        .meta a {
          color: var(--crown);
          border-bottom: 1px dotted var(--linen);
        }
        .meta a:hover {
          background: var(--crown-soft);
        }
        .score {
          font-variant-numeric: tabular-nums;
          font-weight: 500;
        }
        .score.high { color: var(--confidence); }
        .score.medium { color: var(--graphite); }
        .score.low { color: var(--refusal); }
        .conf-label { color: var(--faded); }
        .superseded-note { color: var(--refusal); }
      `}</style>
    </article>
  );
}

function truncate(text: string, n: number): string {
  if (text.length <= n) return text;
  const cut = text.lastIndexOf('. ', n);
  return text.slice(0, cut > n / 2 ? cut + 1 : n) + '…';
}

function hostname(url: string): string {
  try {
    return new URL(url).hostname;
  } catch {
    return url;
  }
}
