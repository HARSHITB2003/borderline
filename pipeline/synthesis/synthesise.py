"""Final synthesis stage. Calls Claude with strict citation prompt; parses citations."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Optional

from pipeline.config import CONFIG, Config
from pipeline.synthesis.prompts import SYNTHESIS_SYSTEM, SYNTHESIS_USER, REFUSAL_USER
from pipeline.types import RetrievedChunk

log = logging.getLogger(__name__)


@dataclass
class SynthesisResult:
    answer: str
    refused: bool
    cited_indices: list[int]
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    notes: list[str] = field(default_factory=list)


def format_chunks(chunks: list[RetrievedChunk]) -> str:
    """Render retrieved chunks for the synthesis prompt with [n] citation numbers."""
    out: list[str] = []
    for i, rc in enumerate(chunks, start=1):
        m = rc.chunk.metadata
        in_force = m.in_force_from or "(undated)"
        until = f" — until {m.in_force_until}" if m.in_force_until else ""
        block = (
            f"[{i}] CHUNK_ID: {rc.chunk.chunk_id}\n"
            f"    SOURCE: {m.title}\n"
            f"    SECTION: {rc.chunk.section_ref}\n"
            f"    DOC_TYPE: {m.doc_type}\n"
            f"    IN FORCE: from {in_force}{until}\n"
            f"    URL: {m.source_url}\n"
            f"    TEXT: {rc.chunk.text}"
        )
        out.append(block)
    return "\n\n".join(out)


_CITATION_RE = re.compile(r"\[(\d+)\]")


def parse_citations(answer: str) -> list[int]:
    """Return the unique citation numbers used in the answer, in first-appearance order."""
    seen: list[int] = []
    for m in _CITATION_RE.finditer(answer):
        n = int(m.group(1))
        if n not in seen:
            seen.append(n)
    return seen


def _claude_call(system: str, user: str, model: str, api_key: str) -> tuple[str, int, int]:
    import anthropic
    client = anthropic.Anthropic(api_key=api_key)
    resp = client.messages.create(
        model=model,
        max_tokens=1024,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    text_parts = [b.text for b in resp.content if getattr(b, "type", "") == "text"]
    text = "".join(text_parts).strip()
    in_tok = getattr(resp.usage, "input_tokens", 0)
    out_tok = getattr(resp.usage, "output_tokens", 0)
    return text, in_tok, out_tok


def _groq_call(system: str, user: str, model: str, api_key: str) -> tuple[str, int, int]:
    """Groq uses the OpenAI-compatible chat completions API."""
    import httpx
    resp = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "max_tokens": 1024,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        },
        timeout=60.0,
    )
    resp.raise_for_status()
    data = resp.json()
    text = data["choices"][0]["message"]["content"].strip()
    usage = data.get("usage", {})
    return text, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))


def _stub_answer(question: str, chunks: list[RetrievedChunk]) -> str:
    """When ANTHROPIC_API_KEY is not set, generate a deterministic skeleton so dev still works."""
    if not chunks:
        return (
            "I cannot answer this question. The corpus does not contain a chunk above the confidence "
            "threshold for your query. For advice specific to your case, consult an OISC-regulated "
            "immigration adviser."
        )
    cites = "".join(f"[{i+1}]" for i in range(min(3, len(chunks))))
    top = chunks[0]
    return (
        f"[anthropic key not set; skeleton answer] {top.chunk.section_ref} of "
        f"{top.chunk.metadata.title} states: \"{top.chunk.text[:240].rstrip()}...\" {cites}"
    )


def synthesise(
    question: str,
    chunks: list[RetrievedChunk],
    refuse: bool = False,
    config: Config = CONFIG,
) -> SynthesisResult:
    """Compose the final answer (or refusal). Returns parsed citations."""
    if refuse:
        user = REFUSAL_USER.format(
            question=question,
            threshold=config.refusal_threshold,
            formatted_chunks=format_chunks(chunks),
        )
    else:
        user = SYNTHESIS_USER.format(
            question=question,
            formatted_chunks=format_chunks(chunks),
        )

    notes: list[str] = []
    provider = config.synthesis_provider
    model_used = config.synthesis_provider_model

    if provider == "groq":
        try:
            answer, in_tok, out_tok = _groq_call(
                SYNTHESIS_SYSTEM, user, config.groq_model, config.groq_api_key,
            )
        except Exception as e:
            log.exception("groq synthesis failed")
            notes.append(f"groq error, returning skeleton: {e}")
            answer = _stub_answer(question, chunks)
            in_tok = out_tok = 0
    elif provider == "anthropic":
        try:
            answer, in_tok, out_tok = _claude_call(
                SYNTHESIS_SYSTEM, user, config.synthesis_model, config.anthropic_api_key,
            )
        except Exception as e:
            log.exception("anthropic synthesis failed")
            notes.append(f"anthropic error, returning skeleton: {e}")
            answer = _stub_answer(question, chunks)
            in_tok = out_tok = 0
    else:
        notes.append("no synthesis key set (GROQ_API_KEY or ANTHROPIC_API_KEY); returning skeleton")
        answer = _stub_answer(question, chunks)
        in_tok = out_tok = 0

    return SynthesisResult(
        answer=answer,
        refused=refuse,
        cited_indices=parse_citations(answer),
        model=model_used,
        input_tokens=in_tok,
        output_tokens=out_tok,
        notes=notes,
    )
