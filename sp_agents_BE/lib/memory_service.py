"""Write and search client memories across Postgres and Pinecone."""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import delete, select

from lib.client_models import MemoryWrite
from lib.db import async_session_maker
from lib.embeddings import embed_text
from lib.memory_ingest import (
    TextChunk,
    build_chunks_for_write,
    clip_for_pinecone_metadata,
)
from lib.memory_rag import sources_from_memories, synthesize_rag_answer
from lib.models import ClientMemory
from lib.pinecone_client import get_client_memory_index, wait_until_index_ready

_log = logging.getLogger(__name__)

_MAX_CLIENT_IDS_FILTER = 100
_UPSERT_BATCH = 32
_EMBED_CONCURRENCY = 8


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _memory_to_dict(row: ClientMemory) -> dict:
    return {
        "id": row.id,
        "client_id": row.client_id,
        "type": row.type,
        "source_kind": row.source_kind,
        "source_ref": row.source_ref,
        "content": row.content,
        "agent_id": row.agent_id,
        "tags": list(row.tags or []),
        "source": row.source,
        "chunk_count": row.chunk_count,
        "last_indexed_at": row.last_indexed_at,
        "index_error": row.index_error,
        "created_at": row.created_at,
    }


def _memory_display_content(row: dict) -> str:
    ref = (row.get("source_ref") or "").strip()
    if ref:
        return ref
    return str(row.get("content") or "").strip()


def _pinecone_enabled() -> bool:
    return bool((os.environ.get("PINECONE_API_KEY") or "").strip())


async def _delete_pinecone_for_memory(memory_id: str) -> None:
    if not _pinecone_enabled():
        return
    await wait_until_index_ready()
    index = get_client_memory_index()

    def _run_delete() -> None:
        try:
            index.delete(filter={"memory_id": {"$eq": memory_id}})
        except Exception as e:
            _log.debug("Pinecone filter delete memory_id=%s: %s", memory_id, e)
        try:
            index.delete(ids=[memory_id])
        except Exception as e:
            _log.debug("Pinecone legacy id delete %s: %s", memory_id, e)

    await asyncio.to_thread(_run_delete)


async def _embed_chunks(chunks: list[TextChunk]) -> list[list[float]]:
    sem = asyncio.Semaphore(_EMBED_CONCURRENCY)

    async def one(text: str) -> list[float]:
        async with sem:
            return await embed_text(text)

    return await asyncio.gather(*[one(c.text) for c in chunks])


class MemoryService:
    async def write(self, payload: MemoryWrite) -> dict:
        try:
            chunks = await build_chunks_for_write(
                source_kind=payload.source_kind,
                source_ref=payload.source_ref,
                google_access_token=payload.google_access_token,
            )
        except httpx.HTTPStatusError as e:
            _log.warning("memory ingest HTTP error: %s", e)
            raise ValueError(_ingest_http_message(e)) from e
        except ValueError:
            raise
        except Exception as e:
            _log.exception("memory ingest failed")
            raise ValueError(f"Could not read source: {e}") from e

        if not chunks:
            raise ValueError("No indexable content was produced (empty source).")

        now = _now()
        row = ClientMemory(
            client_id=payload.client_id,
            type=payload.type,
            source_kind=payload.source_kind,
            source_ref=(payload.source_ref or "").strip(),
            content="",
            agent_id=payload.agent_id,
            tags=payload.tags,
            source=payload.source,
            created_at=now,
            chunk_count=len(chunks),
            last_indexed_at=now,
            index_error=None,
        )
        async with async_session_maker() as session:
            session.add(row)
            await session.commit()
            await session.refresh(row)
        memory_id = row.id

        if _pinecone_enabled():
            await _delete_pinecone_for_memory(memory_id)
            tags_str = ",".join(payload.tags) if payload.tags else ""
            try:
                embeddings = await _embed_chunks(chunks)
                await wait_until_index_ready()
                index = get_client_memory_index()
                batch: list[dict] = []
                for ch, emb in zip(chunks, embeddings):
                    vid = f"{memory_id}__{ch.chunk_key}"[:500]
                    meta = {
                        "firestore_id": memory_id,
                        "memory_id": memory_id,
                        "client_id": payload.client_id,
                        "agent_id": payload.agent_id,
                        "memory_type": payload.type,
                        "source_kind": payload.source_kind,
                        "source_ref": clip_for_pinecone_metadata(
                            (payload.source_ref or "").strip()
                        )[:1000],
                        "chunk_key": str(ch.chunk_key)[:200],
                        "chunk_text": clip_for_pinecone_metadata(ch.text),
                        "tags": tags_str,
                        "created_at": now.isoformat(),
                    }
                    if ch.sheet_tab:
                        meta["sheet_tab"] = str(ch.sheet_tab)[:200]
                    if ch.row_number is not None:
                        meta["row_number"] = int(ch.row_number)
                    if ch.chunk_index is not None:
                        meta["chunk_index"] = int(ch.chunk_index)
                    if ch.char_start is not None:
                        meta["char_start"] = int(ch.char_start)
                    if ch.char_end is not None:
                        meta["char_end"] = int(ch.char_end)
                    batch.append({"id": vid, "values": emb, "metadata": meta})
                    if len(batch) >= _UPSERT_BATCH:

                        def _up(b: list[dict] = batch) -> None:
                            index.upsert(vectors=b)

                        await asyncio.to_thread(_up)
                        batch = []
                if batch:

                    def _up2(b: list[dict] = batch) -> None:
                        index.upsert(vectors=b)

                    await asyncio.to_thread(_up2)
            except Exception as e:
                _log.exception("Pinecone upsert failed for memory %s", memory_id)
                async with async_session_maker() as session:
                    db_row = await session.get(ClientMemory, memory_id)
                    if db_row:
                        db_row.index_error = str(e)[:2000]
                        await session.commit()
                raise

        return _memory_to_dict(row)

    async def delete(self, client_id: str, memory_id: str) -> bool:
        async with async_session_maker() as session:
            row = await session.get(ClientMemory, memory_id)
            if row is None or row.client_id != client_id:
                return False
            await session.delete(row)
            await session.commit()
        try:
            await _delete_pinecone_for_memory(memory_id)
        except Exception as e:
            _log.warning("Pinecone delete failed for memory %s: %s", memory_id, e)
        return True

    async def list_for_client(self, client_id: str, limit: int = 50) -> list[dict]:
        async with async_session_maker() as session:
            stmt = (
                select(ClientMemory)
                .where(ClientMemory.client_id == client_id)
                .order_by(ClientMemory.created_at.desc())
                .limit(limit)
            )
            result = await session.execute(stmt)
            rows = result.scalars().all()
        out = [_memory_to_dict(r) for r in rows]
        for r in out:
            r["content"] = _memory_display_content(r)
        return out

    async def _get_memory(self, memory_id: str, client_id: str) -> dict | None:
        async with async_session_maker() as session:
            row = await session.get(ClientMemory, memory_id)
            if row is None or row.client_id != client_id:
                return None
            return _memory_to_dict(row)

    async def _pinecone_query(
        self,
        query: str,
        *,
        top_k: int,
        allowed_client_ids: list[str],
    ) -> list[Any]:
        if not _pinecone_enabled():
            return []
        ids = [x.strip() for x in allowed_client_ids if x and str(x).strip()]
        if not ids:
            return []
        if len(ids) > _MAX_CLIENT_IDS_FILTER:
            ids = ids[:_MAX_CLIENT_IDS_FILTER]

        embedding = await embed_text(query)
        await wait_until_index_ready()
        index = get_client_memory_index()
        pine_filter: dict = (
            {"client_id": {"$eq": ids[0]}}
            if len(ids) == 1
            else {"client_id": {"$in": ids}}
        )
        results = index.query(
            vector=embedding,
            top_k=top_k,
            filter=pine_filter,
            include_metadata=True,
        )
        return list(results.matches or [])

    @staticmethod
    def _match_to_row(
        match: Any,
        *,
        pg_row: dict | None,
        chunk_text: str,
    ) -> dict:
        meta = match.metadata or {}
        cid = meta.get("client_id") or (pg_row or {}).get("client_id")
        mem_id = meta.get("memory_id") or meta.get("firestore_id") or match.id
        base = dict(pg_row) if pg_row else {}
        base.update({
            "id": mem_id,
            "client_id": cid,
            "score": match.score,
            "content": chunk_text,
        })
        if "type" not in base or not base.get("type"):
            base["type"] = "context"
        if not base.get("source_kind") and meta.get("source_kind"):
            base["source_kind"] = meta.get("source_kind")
        if not base.get("source_ref") and meta.get("source_ref"):
            base["source_ref"] = meta.get("source_ref")
        return base

    async def search(
        self,
        query: str,
        *,
        top_k: int = 10,
        allowed_client_ids: list[str],
        for_rag: bool = False,
    ) -> list[dict]:
        if not _pinecone_enabled():
            return await self._search_postgres_fallback(query, top_k, allowed_client_ids)

        fetch_k = min(100, max(top_k * 8, top_k + 20))
        matches = await self._pinecone_query(
            query, top_k=fetch_k, allowed_client_ids=allowed_client_ids
        )
        if not matches:
            return []

        allowed = {x.strip() for x in allowed_client_ids if x and str(x).strip()}
        keys: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()
        for match in matches:
            meta = match.metadata or {}
            cid = str(meta.get("client_id") or "")
            if not cid or cid not in allowed:
                continue
            memory_id = str(meta.get("memory_id") or meta.get("firestore_id") or "")
            if not memory_id:
                memory_id = str(meta.get("firestore_id") or match.id).split("__")[0]
            k = (memory_id, cid)
            if k not in seen:
                seen.add(k)
                keys.append(k)
        pg_cache: dict[tuple[str, str], dict | None] = {}
        for mid, cid in keys:
            pg_cache[(mid, cid)] = await self._get_memory(mid, cid)

        candidates: list[dict] = []
        for match in matches:
            meta = match.metadata or {}
            cid = str(meta.get("client_id") or "")
            if not cid or cid not in allowed:
                continue
            memory_id = str(meta.get("memory_id") or meta.get("firestore_id") or "")
            if not memory_id:
                memory_id = str(meta.get("firestore_id") or match.id).split("__")[0]

            chunk_text = str(meta.get("chunk_text") or "").strip()
            pg = pg_cache.get((memory_id, cid))
            if pg is None and chunk_text:
                row = self._match_to_row(match, pg_row=None, chunk_text=chunk_text)
                candidates.append(row)
                continue
            if pg is None:
                continue
            if not chunk_text:
                chunk_text = _memory_display_content(pg)
            row = self._match_to_row(match, pg_row=pg, chunk_text=chunk_text)
            candidates.append(row)

        if not candidates:
            return []

        if for_rag:
            return _limit_per_memory(candidates, max_per=3)[: max(top_k * 3, top_k)]

        deduped = _dedupe_best_per_memory(candidates)
        deduped.sort(key=lambda r: float(r.get("score") or 0), reverse=True)
        return deduped[:top_k]

    async def _search_postgres_fallback(
        self,
        query: str,
        top_k: int,
        allowed_client_ids: list[str],
    ) -> list[dict]:
        """Simple text match when Pinecone is not configured."""
        needle = query.strip().casefold()
        if not needle:
            return []
        allowed = {x.strip() for x in allowed_client_ids if x and str(x).strip()}
        out: list[dict] = []
        async with async_session_maker() as session:
            stmt = (
                select(ClientMemory)
                .where(ClientMemory.client_id.in_(list(allowed)))
                .order_by(ClientMemory.created_at.desc())
                .limit(top_k * 5)
            )
            result = await session.execute(stmt)
            for row in result.scalars().all():
                d = _memory_to_dict(row)
                d["content"] = _memory_display_content(d)
                hay = f"{d.get('source_ref', '')} {d.get('content', '')}".casefold()
                if needle in hay:
                    d["score"] = 1.0
                    out.append(d)
                if len(out) >= top_k:
                    break
        return out

    async def rag_answer(
        self,
        query: str,
        *,
        top_k: int = 8,
        allowed_client_ids: list[str],
        model_config: dict | None = None,
    ) -> dict:
        rows = await self.search(
            query,
            top_k=top_k,
            allowed_client_ids=allowed_client_ids,
            for_rag=True,
        )
        if not rows:
            return {
                "answer": "No relevant memories were found for this question in the selected scope.",
                "sources": [],
                "retrieval_count": 0,
            }
        answer = await synthesize_rag_answer(query, rows, model_config=model_config)
        return {
            "answer": answer,
            "sources": sources_from_memories(rows),
            "retrieval_count": len(rows),
        }

    def _memory_rows_to_slim(self, rows: list[dict]) -> list[dict]:
        slim: list[dict] = []
        for r in rows:
            slim.append({
                "id": r.get("id"),
                "client_id": r.get("client_id"),
                "type": r.get("type"),
                "source_kind": r.get("source_kind"),
                "source_ref": r.get("source_ref"),
                "content": r.get("content"),
                "tags": r.get("tags") or [],
                "source": r.get("source"),
                "score": r.get("score"),
                "created_at": str(r.get("created_at") or ""),
            })
        return slim

    async def memory_search_with_answer(
        self,
        query: str,
        *,
        top_k: int = 12,
        allowed_client_ids: list[str],
        model_config: dict | None = None,
    ) -> dict:
        rows = await self.search(
            query,
            top_k=top_k,
            allowed_client_ids=allowed_client_ids,
            for_rag=True,
        )
        slim = self._memory_rows_to_slim(rows)
        if not rows:
            return {
                "answer": (
                    "No relevant memories were found for this question in the selected scope."
                ),
                "memories": [],
                "sources": [],
                "retrieval_count": 0,
            }
        answer = await synthesize_rag_answer(query, rows, model_config=model_config)
        return {
            "answer": answer,
            "memories": slim,
            "sources": sources_from_memories(rows),
            "retrieval_count": len(rows),
        }


def _dedupe_best_per_memory(rows: list[dict]) -> list[dict]:
    best: dict[str, dict] = {}
    for r in rows:
        mid = str(r.get("id") or "")
        if not mid:
            continue
        sc = float(r.get("score") or 0)
        prev = best.get(mid)
        if prev is None or sc > float(prev.get("score") or 0):
            best[mid] = r
    return list(best.values())


def _limit_per_memory(rows: list[dict], *, max_per: int) -> list[dict]:
    counts: dict[str, int] = {}
    out: list[dict] = []
    for r in sorted(rows, key=lambda x: float(x.get("score") or 0), reverse=True):
        mid = str(r.get("id") or "")
        if not mid:
            continue
        c = counts.get(mid, 0)
        if c >= max_per:
            continue
        counts[mid] = c + 1
        out.append(r)
    return out


def _ingest_http_message(exc: httpx.HTTPStatusError) -> str:
    status = exc.response.status_code
    try:
        body = exc.response.json()
        reason = body.get("error", {}).get("message", "")
    except Exception:
        reason = str(exc)
    if status == 401:
        return "Google returned 401: token invalid or expired."
    if status == 403:
        return f"Google returned 403: {reason or 'forbidden (enable APIs / check scopes)'}"
    if status == 404:
        return f"Source not found (404): {reason}"
    return f"Upstream HTTP {status}: {reason or exc}"
