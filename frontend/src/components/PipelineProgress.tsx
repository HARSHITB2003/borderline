'use client';

export type StageState = {
  key: 'retrieval' | 'rerank' | 'synthesis';
  label: string;
  sub: string;
  status: 'pending' | 'running' | 'done';
  ms?: number;
};

export function PipelineProgress({ stages }: { stages: StageState[] }) {
  return (
    <div className="pipeline">
      {stages.map((s) => (
        <div key={s.key} className={`stage ${s.status}`}>
          <span className="dot" aria-hidden="true" />
          <span className="label">{s.label}</span>
          <span className="sub">{s.sub}</span>
          {s.ms !== undefined && <span className="ms">{s.ms} ms</span>}
        </div>
      ))}
      <style jsx>{`
        .pipeline {
          margin: 24px 0 40px 0;
          font-family: var(--font-mono);
          font-size: 11px;
          color: var(--pencil);
          letter-spacing: 0.05em;
        }
        .stage {
          display: grid;
          grid-template-columns: 14px 1fr auto auto;
          column-gap: 12px;
          align-items: center;
          padding: 6px 0;
          border-bottom: 1px solid var(--linen);
        }
        .dot {
          width: 7px;
          height: 7px;
          border-radius: 50%;
          background: var(--linen);
          display: inline-block;
          margin-left: 3px;
        }
        .stage.running .dot {
          background: var(--crown);
          animation: pulse 1.2s ease-in-out infinite;
        }
        .stage.done .dot {
          background: var(--confidence);
        }
        .stage.done .label,
        .stage.done .sub {
          color: var(--graphite);
        }
        .stage.running .label {
          color: var(--ink);
        }
        .label {
          text-transform: lowercase;
        }
        .sub {
          color: var(--faded);
          padding-right: 8px;
        }
        .ms {
          color: var(--pencil);
          font-variant-numeric: tabular-nums;
          min-width: 60px;
          text-align: right;
        }
        @keyframes pulse {
          0%, 100% { opacity: 1; }
          50% { opacity: 0.35; }
        }
      `}</style>
    </div>
  );
}
