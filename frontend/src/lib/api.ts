// Minimal API client. SSE for the streaming pipeline events.

export type StageEvent = {
  stage: 'retrieval' | 'rerank' | 'synthesis';
  status: 'started' | 'completed';
  ms?: number;
};

export type SourceCard = {
  n: number;
  chunk_id: string;
  doc_id: string;
  title: string;
  section_ref: string;
  text: string;
  source_url: string;
  published_date: string;
  in_force_from: string | null;
  in_force_until: string | null;
  superseded_by: string[];
  rerank_score: number;
  rrf_score?: number;
  bm25_score?: number;
  vector_score?: number;
};

export type PipelineResult = {
  question: string;
  answer: string;
  refused: boolean;
  refusal_threshold: number;
  cited: SourceCard[];
  all_top_chunks: SourceCard[];
  trace: {
    bm25_top: { chunk_id: string; section_ref: string; score: number }[];
    vector_top: { chunk_id: string; section_ref: string; score: number }[];
    rrf_top: { chunk_id: string; section_ref: string; score: number }[];
    bm25_count: number;
    vector_count: number;
    bm25_ms: number;
    vector_ms: number;
    rrf_ms: number;
  };
  timings_ms: { retrieval?: number; rerank?: number; synthesis?: number; total: number };
  pipeline_meta: {
    embedding_provider: string;
    embedding_model: string;
    rerank_provider: string;
    rerank_model: string;
    top_k_retrieve: number;
    top_k_rerank: number;
    top_k_context: number;
    max_rerank_score: number;
    refusal_triggered: boolean;
  };
  synthesis_meta: {
    model: string;
    input_tokens: number;
    output_tokens: number;
    cited_indices: number[];
  };
  notes: string[];
};

export type AboutInfo = {
  synthesis_provider: string;
  synthesis_model: string;
  synthesis_configured: boolean;
  embedding_provider: string;
  embedding_model: string;
  rerank_provider: string;
  rerank_model: string;
  refusal_threshold: number;
  top_k_retrieve: number;
  top_k_rerank: number;
  top_k_context: number;
  storage_backend: string;
};

export type CorpusStats = {
  documents: number;
  chunks_indexed: number;
  by_type: Record<string, number>;
  by_route: Record<string, number>;
};

const API = '/api/borderline';

export async function checkApiReachable(): Promise<boolean> {
  try {
    const r = await fetch(`${API}/health`, { cache: 'no-store' });
    return r.ok;
  } catch {
    return false;
  }
}

export async function getAbout(): Promise<AboutInfo> {
  const r = await fetch(`${API}/about`, { cache: 'no-store' });
  if (!r.ok) throw new Error('about fetch failed');
  return r.json();
}

export async function getCorpusStats(): Promise<CorpusStats> {
  const r = await fetch(`${API}/corpus/stats`, { cache: 'no-store' });
  if (!r.ok) throw new Error('corpus stats fetch failed');
  return r.json();
}

export async function streamQuery(
  question: string,
  onStage: (e: StageEvent) => void,
  onResult: (r: PipelineResult) => void,
  onError: (msg: string) => void,
): Promise<void> {
  // EventSource doesn't support POST, so use fetch + ReadableStream parsing.
  const resp = await fetch(`${API}/query/stream`, {
    method: 'POST',
    headers: { 'content-type': 'application/json', accept: 'text/event-stream' },
    body: JSON.stringify({ question }),
  });
  if (!resp.ok || !resp.body) {
    onError(`request failed: ${resp.status}`);
    return;
  }
  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buf = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    const events = buf.split('\n\n');
    buf = events.pop() || '';
    for (const evt of events) {
      const lines = evt.split('\n');
      let event = 'message';
      let data = '';
      for (const ln of lines) {
        if (ln.startsWith('event:')) event = ln.slice(6).trim();
        else if (ln.startsWith('data:')) data += ln.slice(5).trim();
      }
      if (!data) continue;
      try {
        const parsed = JSON.parse(data);
        if (event === 'stage') onStage(parsed as StageEvent);
        else if (event === 'result') onResult(parsed as PipelineResult);
        else if (event === 'error') onError(parsed.error || 'unknown error');
      } catch {
        /* ignore */
      }
    }
  }
}
