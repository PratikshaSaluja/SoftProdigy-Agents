"""Pinecone: ensure the client-memory index exists and return Index handles (namespaced per client)."""
from __future__ import annotations

import asyncio
import logging
import os
import threading
import time
from typing import Any

from pinecone import Pinecone, ServerlessSpec
from pinecone.exceptions import UnauthorizedException

_log = logging.getLogger(__name__)

# Matches OpenAI text-embedding-3-small (see lib/embeddings.py).
EMBEDDING_DIMENSION = 1536

# Default index for Firestore-backed client memories (override with PINECONE_CLIENT_MEMORY_INDEX).
DEFAULT_CLIENT_MEMORY_INDEX_NAME = "client-memory"

_pc: Pinecone | None = None
_index_cache: dict[str, Any] = {}
_ensure_lock = threading.Lock()
_ensured_index_names: set[str] = set()
_ready_for_data_plane: set[str] = set()


def _pinecone_auth_help() -> str:
    return (
        "Pinecone returned 401 Unauthorized / Invalid API Key. "
        "Locally you use sp_agents_BE/.env; on Cloud Run the key comes only from Secret Manager "
        "(`sp-agents-pinecone-api-key` → env PINECONE_API_KEY when cloud_run_backend_mount_secrets is true). "
        "They must be the same string as in the Pinecone console (API Keys). "
        "Add a new secret version with the raw key (no quotes), then deploy a new revision so `latest` is read. "
        "Check you did not upload a placeholder (e.g. REPLACE_ME) for sp-agents-pinecone-api-key."
    )


def _api_key() -> str:
    raw = (os.environ.get("PINECONE_API_KEY") or "").strip()
    _log.warning("PINECONE_API_KEY: %s", raw)
    # if raw.startswith("\ufeff"):
    #     raw = raw[1:].strip()
    # # Newlines / spaces from .env or secret managers break auth.
    # key = "".join(raw.split())
    # if len(key) >= 2 and key[0] == key[-1] and key[0] in "\"'":
    #     key = "".join(key[1:-1].split())
    if not raw:
        raise RuntimeError("PINECONE_API_KEY is not set")
    return raw


def get_pinecone() -> Pinecone:
    global _pc
    if _pc is None:
        key = _api_key()
        _log.warning("PINECONE_API_KEY: %s", key)
        # Placeholders (e.g. REPLACE_ME) or truncated Secret Manager uploads yield short strings and 401 in prod.
        if len(key) < 40:
            _log.warning(
                "PINECONE_API_KEY length is %s (real Pinecone keys are longer). "
                "Local .env may differ from Cloud Run: verify Secret Manager secret "
                "`sp-agents-pinecone-api-key` has the same value as your working local key, then redeploy.",
                len(key),
            )
        _pc = Pinecone(api_key=key)
    return _pc


def client_memory_index_name() -> str:
    """Logical index name for client memories (serverless)."""
    raw = (os.environ.get("PINECONE_CLIENT_MEMORY_INDEX") or "").strip()
    if raw:
        return raw
    # Backward compatibility: single shared index env used elsewhere.
    legacy = (os.environ.get("PINECONE_INDEX_NAME") or "").strip()
    if legacy:
        return legacy
    return DEFAULT_CLIENT_MEMORY_INDEX_NAME


def _list_index_names(pc: Pinecone) -> set[str]:
    try:
        listing = pc.list_indexes()
    except UnauthorizedException as e:
        raise RuntimeError(_pinecone_auth_help()) from e
    if hasattr(listing, "names"):
        return set(listing.names())
    indexes = getattr(listing, "indexes", None) or []
    out: set[str] = set()
    for item in indexes:
        name = getattr(item, "name", None)
        if name:
            out.add(name)
    return out


def ensure_client_memory_index(name: str | None = None) -> str:
    """Create the serverless index if missing. Returns the resolved index name. Thread-safe."""
    name = name or client_memory_index_name()
    if not name:
        name = DEFAULT_CLIENT_MEMORY_INDEX_NAME

    if name in _ensured_index_names:
        return name

    with _ensure_lock:
        if name in _ensured_index_names:
            return name

        pc = get_pinecone()
        existing = _list_index_names(pc)
        if name in existing:
            _ensured_index_names.add(name)
            return name

        cloud = (os.environ.get("PINECONE_SERVERLESS_CLOUD") or "aws").strip()
        region = (os.environ.get("PINECONE_SERVERLESS_REGION") or "us-east-1").strip()

        try:
            pc.create_index(
                name=name,
                dimension=EMBEDDING_DIMENSION,
                metric="cosine",
                spec=ServerlessSpec(cloud=cloud, region=region),
            )
            _log.info("Created Pinecone serverless index %r (%s / %s)", name, cloud, region)
        except UnauthorizedException as e:
            raise RuntimeError(_pinecone_auth_help()) from e
        except Exception as e:
            err = str(e).lower()
            if "already exists" in err or "409" in err or "duplicate" in err:
                _log.info("Pinecone index %r already exists (concurrent create); continuing", name)
            else:
                raise

        _ensured_index_names.add(name)
        return name


def _describe_index_status_ready(desc: Any) -> bool:
    """Best-effort: serverless index is ready for upserts."""
    if desc is None:
        return False
    st = getattr(desc, "status", None)
    if st is not None:
        if getattr(st, "ready", None) is True:
            return True
        state = getattr(st, "state", None)
        if state is not None:
            s = str(getattr(state, "name", state)).upper()
            if any(x in s for x in ("INIT", "PENDING", "CREATING", "SCALING", "TERMINATING")):
                return False
            if s in ("READY", "READY_TO_USE", "ACTIVE") or "READY" in s:
                return True
    if getattr(desc, "ready", None) is True:
        return True
    # Some SDK responses omit flags but include a data-plane host once provisioned.
    host = getattr(desc, "host", None)
    if isinstance(host, str) and len(host) > 4 and "." in host:
        return True
    return False


def invalidate_index_cache(name: str | None = None) -> None:
    """Drop cached Index handle (e.g. after index becomes ready or on reconnect)."""
    global _index_cache
    if name is None:
        _index_cache = {}
    else:
        _index_cache.pop(name, None)


async def wait_until_index_ready(name: str | None = None, *, max_wait_s: float = 180.0) -> str:
    """Poll ``describe_index`` until the index is ready (serverless provisioning). Non-blocking."""
    resolved = ensure_client_memory_index(name)
    if resolved in _ready_for_data_plane:
        return resolved

    pc = get_pinecone()
    deadline = time.monotonic() + max_wait_s
    while time.monotonic() < deadline:

        def _describe() -> Any:
            return pc.describe_index(resolved)

        try:
            desc = await asyncio.to_thread(_describe)
        except UnauthorizedException as e:
            raise RuntimeError(_pinecone_auth_help()) from e
        except Exception as e:
            _log.warning("Pinecone describe_index(%r): %s", resolved, e)
            desc = None

        if desc is not None and _describe_index_status_ready(desc):
            _log.info("Pinecone index %r is ready for data plane", resolved)
            invalidate_index_cache(resolved)
            _ready_for_data_plane.add(resolved)
            return resolved

        await asyncio.sleep(2.0)

    raise RuntimeError(
        f"Pinecone index {resolved!r} did not become ready within {max_wait_s:.0f}s; "
        "check the Pinecone console or try again later."
    )


def get_client_memory_index(name: str | None = None):
    """Return a Pinecone Index for client memories; ensures the index exists first."""
    resolved = ensure_client_memory_index(name)
    if resolved not in _index_cache:
        pc = get_pinecone()
        _index_cache[resolved] = pc.Index(resolved)
    return _index_cache[resolved]


def get_index():
    """Backward-compatible alias: same as get_client_memory_index()."""
    return get_client_memory_index()
