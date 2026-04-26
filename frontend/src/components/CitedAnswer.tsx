'use client';

import type { SourceCard } from '@/lib/api';

type Props = {
  text: string;
  refused: boolean;
  cards: SourceCard[];
  hoveredCitation: number | null;
  onHoverCitation: (n: number | null) => void;
};

export function CitedAnswer({ text, refused, cards, hoveredCitation, onHoverCitation }: Props) {
  const validNums = new Set(cards.map((c) => c.n));

  // Split on inline [n] tokens, render numbers as anchors that scroll to the source card.
  const parts = renderWithCitations(text, validNums);

  return (
    <div
      className={`answer ${refused ? 'refused' : ''}`}
      role={refused ? 'note' : 'article'}
    >
      {parts.map((p, i) => {
        if (p.kind === 'text') return <span key={i}>{p.value}</span>;
        const isHovered = hoveredCitation === p.value;
        return (
          <a
            key={i}
            href={`#source-${p.value}`}
            className={`cite ${isHovered ? 'hovered' : ''}`}
            onMouseEnter={() => onHoverCitation(p.value)}
            onMouseLeave={() => onHoverCitation(null)}
          >
            [{p.value}]
          </a>
        );
      })}

      <style jsx>{`
        .answer {
          font-family: var(--font-serif);
          font-size: 18px;
          color: var(--ink);
          line-height: 1.75;
          max-width: 680px;
          margin-top: 18px;
          white-space: pre-wrap;
        }
        .answer.refused {
          color: var(--refusal);
        }
        :global(.cite) {
          font-family: var(--font-mono);
          font-size: 12px;
          color: var(--crown);
          padding: 0 2px;
          margin: 0 1px;
          border: none;
          vertical-align: super;
          text-decoration: none;
          line-height: 1;
          border-radius: 1px;
          background: transparent;
        }
        :global(.cite:hover),
        :global(.cite.hovered) {
          background: var(--crown-soft);
          color: var(--crown);
        }
      `}</style>
    </div>
  );
}

type Part = { kind: 'text'; value: string } | { kind: 'cite'; value: number };

function renderWithCitations(text: string, valid: Set<number>): Part[] {
  const out: Part[] = [];
  const re = /\[(\d+)\]/g;
  let last = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text)) !== null) {
    const n = parseInt(m[1], 10);
    if (!valid.has(n)) continue;
    if (m.index > last) out.push({ kind: 'text', value: text.slice(last, m.index) });
    out.push({ kind: 'cite', value: n });
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push({ kind: 'text', value: text.slice(last) });
  return out;
}
