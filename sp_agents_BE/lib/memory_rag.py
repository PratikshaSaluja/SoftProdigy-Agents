"""RAG synthesis over retrieved client memories (OpenAI chat on top of vector search)."""
import logging
import os
from typing import Any

from openai import AsyncOpenAI

_log = logging.getLogger(__name__)

_RAG_SYSTEM = """You are a precise assistant for an agency CRM. You answer using ONLY the numbered MEMORY EXCERPTS below.

Rules:
- If the excerpts do not answer the question, say clearly that nothing relevant was found and summarize what *was* retrieved.
- Cite sources with bracket numbers like [1], [2] that match the excerpt numbers.
- Do not invent client facts, dates, or commitments that are not in the excerpts.
- Keep the answer concise; use short bullets when listing multiple points."""

_client: AsyncOpenAI | None = None


def resolve_memory_rag_model(model_config: dict | None) -> str:
    """Model for OpenAI chat completion in memory RAG.

    Order: ``config.memory_rag_model`` (Client agent Firestore config), then
    ``MEMORY_RAG_MODEL`` env, then ``gpt-4o-mini``.
    """
    cfg = model_config if isinstance(model_config, dict) else {}
    raw = (cfg.get("memory_rag_model") or "").strip()
    if raw:
        return raw
    env = (os.environ.get("MEMORY_RAG_MODEL") or "").strip()
    if env:
        return env
    return "gpt-4o-mini"


def _get_openai() -> AsyncOpenAI:
    global _client
    if _client is None:
        key = (os.environ.get("OPENAI_API_KEY") or "").strip()
        if not key:
            raise RuntimeError("OPENAI_API_KEY is not set; memory RAG synthesis requires it.")
        _client = AsyncOpenAI(api_key=key)
    return _client


def _truncate_excerpt(content: str, max_chars: int = 1800) -> str:
    c = (content or "").strip()
    if len(c) <= max_chars:
        return c
    return c[: max_chars - 3] + "…"


def build_rag_context(memories: list[dict]) -> str:
    """Format retrieved memories as numbered blocks for the LLM."""
    parts: list[str] = []
    for i, r in enumerate(memories, start=1):
        sk = r.get("source_kind") or ""
        ref = r.get("source_ref") or ""
        parts.append(
            f"[{i}] type={r.get('type')} source_kind={sk} source_ref={ref} "
            f"client_id={r.get('client_id')} tags={','.join(r.get('tags') or [])} "
            f"score={r.get('score', '')}\n"
            f"{_truncate_excerpt(str(r.get('content') or ''))}"
        )
    return "\n\n".join(parts)


async def synthesize_rag_answer(
    question: str,
    memories: list[dict],
    *,
    model_config: dict | None = None,
) -> str:
    """Turn retrieved memory rows into a grounded natural-language answer."""
    if not memories:
        return "No memories were retrieved; there is nothing to base an answer on."

    context = build_rag_context(memories)
    model = resolve_memory_rag_model(model_config)
    client = _get_openai()

    user_block = (
        f"MEMORY EXCERPTS:\n\n{context}\n\n---\n\nQUESTION:\n{question.strip()}"
    )

    try:
        resp = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": _RAG_SYSTEM},
                {"role": "user", "content": user_block},
            ],
            max_tokens=1200,
            temperature=0.2,
        )
    except Exception as e:
        _log.warning("RAG chat completion failed: %s", e)
        raise

    msg = resp.choices[0].message.content
    return (msg or "").strip() or "The model returned an empty answer."


def sources_from_memories(memories: list[dict]) -> list[dict[str, Any]]:
    """Lightweight citation list for API responses."""
    out: list[dict[str, Any]] = []
    for r in memories:
        content = str(r.get("content") or "")
        snippet = content[:240] + ("…" if len(content) > 240 else "")
        out.append({
            "id": r.get("id"),
            "client_id": r.get("client_id"),
            "type": r.get("type"),
            "source_kind": r.get("source_kind"),
            "source_ref": r.get("source_ref"),
            "score": r.get("score"),
            "content_snippet": snippet,
        })
    return out
