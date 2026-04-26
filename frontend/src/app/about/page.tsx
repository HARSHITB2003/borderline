'use client';

import Link from 'next/link';
import { AboutLive } from './AboutLive';

export default function AboutPage() {
  return (
    <main className="page">
      <div className="container">
        <header className="header">
          <Link href="/" className="back-link mono">← borderline</Link>
        </header>

        <h1 className="h1 serif">how this works</h1>

        <Section label="why this exists">
          <p>
            the most useful thing an AI can do for an international student in the UK in 2026 is refuse to make things up.
          </p>
          <p>
            a confident wrong answer about visa eligibility can cost someone their right to be in the country. the public AI tools available to immigration applicants today are mostly chatbots that hallucinate confidently. that is not a quality issue. that is a category-defining failure for this domain.
          </p>
          <p>
            borderline is the engineering answer to that problem. every claim it makes is grounded in a specific dated source. when it cannot answer, it says so explicitly.
          </p>
        </Section>

        <Section label="the corpus">
          <AboutLive />
          <p>
            primary legislation: immigration acts 1971 and 2014, asylum act 1999, nationality and borders act 2022, illegal migration act 2023.
          </p>
          <p>
            immigration rules: appendices skilled worker, student, graduate, innovator founder, EU, family, long residence, english language.
          </p>
          <p>
            statements of changes: HC 1691 (march 2026), HC 590 (2024), and the may 2025 white paper.
          </p>
          <p>
            case law: leading authorities from the court of appeal and supreme court, including balajigari v sshd [2019] EWCA civ 673 (paragraph 322(1A) deception), R (pathan) v sshd [2020] UKSC 41 (procedural fairness), and mahad v entry clearance officer [2009] UKSC 16 (interpretation of the rules).
          </p>
          <p>
            guidance: skilled worker caseworker guidance (genuineness assessment).
          </p>
          <p className="tight">
            each document is structured-chunked at section or paragraph level. each chunk carries the in-force date as metadata. queries are answered by retrieving and citing chunks.
          </p>
        </Section>

        <Section label="the pipeline">
          <ol className="pipeline-list mono">
            <li><span className="step-n">stage 1</span> BM25 keyword search via fts5 (sqlite) or postgres tsvector</li>
            <li><span className="step-n">stage 2</span> vector similarity search using a bi-encoder (openai text-embedding-3-large at 3072 dims, or local BAAI/bge-small-en-v1.5 free fallback)</li>
            <li><span className="step-n">stage 3</span> reciprocal rank fusion (k=60) merges the two ranked lists without requiring score calibration</li>
            <li><span className="step-n">stage 4</span> cross-encoder reranking via cohere rerank-v3 (or local BAAI/bge-reranker-base) selects the top 6</li>
            <li><span className="step-n">stage 5</span> synthesis with claude sonnet 4.5, constrained to the cited chunks only</li>
          </ol>
          <p>
            if no chunk's reranker score exceeds 0.65, the system refuses to answer rather than hallucinating.
          </p>
        </Section>

        <Section label="why hybrid retrieval">
          <p>
            vector similarity alone fails on queries like "what does paragraph 322(1A) say." paragraph references are exact strings; semantic similarity treats them as noise. BM25 catches them.
          </p>
          <p>
            BM25 alone fails on queries like "can my landlord enter without notice." the answer requires understanding "right of entry," "implied terms," and "quiet enjoyment" — none of which contain those keywords directly. vector similarity catches this.
          </p>
          <p>
            hybrid retrieval covers both modalities. RRF merges them without requiring score calibration.
          </p>
        </Section>

        <Section label="why reranking">
          <p>
            bi-encoder embeddings are fast but lossy. they encode each chunk and the query independently and compute cosine similarity. they cannot model chunk-query interaction.
          </p>
          <p>
            a cross-encoder takes the query and a candidate chunk together and produces a relevance score from their joint representation. this is more accurate but too slow to run over the entire corpus. so we use the bi-encoder for retrieval (fast), then the cross-encoder for reranking the top candidates (accurate).
          </p>
          <p>
            this two-stage architecture is the standard production pattern. most RAG tutorials skip the reranker and lose 10-20% accuracy.
          </p>
        </Section>

        <Section label="evaluation">
          <p>
            borderline is evaluated on a hand-crafted set of 50 question-answer-source triples. of these, 10 are out-of-scope questions the system should refuse to answer.
          </p>
          <p className="tight">
            the eval set, methodology, and most recent results are checked into the repo at <code className="mono">eval/eval_set.json</code> and <code className="mono">eval/results/</code>. these numbers are not great. they are not bad. they are honest. faking your evaluation is the cardinal sin of retrieval systems, so we publish the numbers we actually got, including the cases the system gets wrong.
          </p>
        </Section>

        <Section label="what borderline is not">
          <p>
            borderline is not a solicitor. it does not provide legal advice. for advice on your case, contact an OISC-regulated adviser.
          </p>
          <p>
            borderline is not exhaustive. the seed corpus covers the major work, study, family, and protection routes but not every immigration scenario.
          </p>
          <p>
            borderline is not fast. queries take 3-8 seconds. this is intentional. each stage of the pipeline is visible in the retrieval trace because the user should be able to see exactly what the system considered before it answered.
          </p>
        </Section>

        <Section label="open source">
          <p>
            the corpus, the chunking code, the eval set, and the pipeline source code are public under the MIT licence.
          </p>
        </Section>

        <hr className="divider" />
        <p className="footer mono">
          borderline is a source-grounded retrieval system for UK immigration rules. it is not legal advice. for advice specific to your case, contact an OISC-regulated immigration adviser.
        </p>
      </div>

      <style jsx>{`
        .page { min-height: 100vh; background: var(--paper); }
        .container { max-width: 720px; margin: 0 auto; padding: 80px 28px 80px 28px; }
        .header { margin-bottom: 64px; }
        :global(.back-link) {
          font-family: var(--font-mono);
          font-size: 11px;
          letter-spacing: 0.12em;
          color: var(--pencil);
          border-bottom: 1px solid var(--linen);
          text-transform: lowercase;
        }
        :global(.back-link:hover) { color: var(--crown); border-bottom-color: var(--crown); background: transparent; }
        .h1 {
          font-family: var(--font-serif);
          font-weight: 400;
          font-size: 40px;
          color: var(--ink);
          margin: 0 0 56px 0;
          letter-spacing: -0.01em;
        }
        :global(.about-section) { margin-bottom: 56px; }
        :global(.about-section .label) {
          font-family: var(--font-mono);
          font-size: 11px;
          letter-spacing: 0.15em;
          text-transform: uppercase;
          color: var(--pencil);
          margin: 0 0 16px 0;
        }
        :global(.about-section p) {
          font-family: var(--font-serif);
          font-size: 17px;
          color: var(--ink);
          line-height: 1.75;
          margin: 0 0 14px 0;
          max-width: 640px;
        }
        :global(.about-section p.tight) { color: var(--graphite); }
        :global(.about-section code) {
          font-family: var(--font-mono);
          font-size: 13px;
          background: var(--cream);
          padding: 1px 6px;
          color: var(--graphite);
        }
        :global(.pipeline-list) {
          list-style: none;
          padding: 0;
          margin: 0 0 14px 0;
          font-family: var(--font-mono);
          font-size: 13px;
          color: var(--graphite);
          line-height: 1.85;
        }
        :global(.pipeline-list li) { padding: 4px 0; }
        :global(.step-n) {
          color: var(--crown);
          margin-right: 10px;
          letter-spacing: 0.05em;
        }
        .footer {
          font-family: var(--font-mono);
          font-size: 11px;
          color: var(--pencil);
          line-height: 1.7;
          margin: 0;
        }
      `}</style>
    </main>
  );
}

function Section({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <section className="about-section">
      <div className="label">{label}</div>
      {children}
    </section>
  );
}
