"""LangChain tools for the Client Agent — ClientRepo + MemoryService (user-scoped)."""

import json
from typing import Any

from langchain_core.tools import tool

from lib.client_models import ClientCreate, ClientUpdate
from lib.client_repo import ClientRepo
from lib.memory_service import MemoryService


def _json(obj: Any) -> str:
    return json.dumps(obj, indent=2, default=str)


def _compact_client(row: dict) -> dict:
    return {
        "id": row.get("id"),
        "name": row.get("name"),
        "slug": row.get("slug"),
        "status": row.get("status"),
        "industry": row.get("industry"),
        "account_manager": row.get("account_manager"),
        "contract_value": row.get("contract_value"),
        "discord_channel_id": row.get("discord_channel_id"),
    }


def make_tools(user_id: str, model_config: dict | None = None) -> list:
    """Tools bound to the signed-in user (Firestore + Pinecone access rules)."""
    repo = ClientRepo()
    memory_svc = MemoryService()
    _rag_cfg = model_config if isinstance(model_config, dict) else None

    @tool
    async def list_clients() -> str:
        """List clients you can access (most recent first). Returns id, name, slug, status, industry."""
        page = await repo.list_for_user(user_id, limit=50)
        items = [_compact_client(row) for row in page.get("items") or []]
        return _json({"clients": items, "next_cursor": page.get("next_cursor")})

    @tool
    async def get_client(client_id: str) -> str:
        """Load one client by Firestore document id. Fails if unknown or not authorized."""
        cid = (client_id or "").strip()
        if not cid:
            return "Error: client_id is required."
        row = await repo.get(cid, user_id)
        if not row:
            return f"No client found or access denied for id `{cid}`."
        return _json(_compact_client(row))

    @tool
    async def create_client(
        name: str,
        slug: str,
        industry: str = "",
        account_manager: str = "",
        contract_value: float | None = None,
    ) -> str:
        """Create a client. Slug must be unique kebab-case (e.g. acme-dental). Used for Discord channel name."""
        try:
            payload = ClientCreate(
                name=name.strip(),
                slug=slug.strip().lower(),
                industry=industry.strip() or None,
                account_manager=account_manager.strip() or None,
                contract_value=contract_value,
            )
        except Exception as e:
            return f"Validation error: {e}"
        try:
            row = await repo.create(payload, user_id)
        except Exception as e:
            return f"Create failed: {e}"
        return _json({"created": True, "client": _compact_client(row)})

    @tool
    async def update_client(
        client_id: str,
        name: str = "",
        slug: str = "",
        industry: str = "",
        account_manager: str = "",
        contract_value: float | None = None,
        status: str = "",
    ) -> str:
        """Update fields on a client. Pass only fields to change; omit or leave empty to keep existing."""
        cid = (client_id or "").strip()
        if not cid:
            return "Error: client_id is required."
        data: dict[str, Any] = {}
        if name.strip():
            data["name"] = name.strip()
        if slug.strip():
            data["slug"] = slug.strip().lower()
        if industry.strip():
            data["industry"] = industry.strip()
        if account_manager.strip():
            data["account_manager"] = account_manager.strip()
        if contract_value is not None:
            data["contract_value"] = contract_value
        st = status.strip().lower()
        if st:
            if st not in ("active", "at-risk", "churned"):
                return f"Invalid status `{status}`. Use active, at-risk, or churned."
            data["status"] = st
        if not data:
            return "No fields to update. Provide at least one of name, slug, industry, account_manager, contract_value, status."
        try:
            upd = ClientUpdate(**data)
        except Exception as e:
            return f"Validation error: {e}"
        row = await repo.update(cid, upd, user_id)
        if not row:
            return f"Update failed or access denied for id `{cid}`."
        return _json({"updated": True, "client": _compact_client(row)})

    @tool
    async def delete_client(client_id: str) -> str:
        """Permanently delete a client you can access. Irreversible — confirm with the user first."""
        cid = (client_id or "").strip()
        if not cid:
            return "Error: client_id is required."
        ok = await repo.delete(cid, user_id)
        if not ok:
            return f"Delete failed or access denied for id `{cid}`."
        return _json({"deleted": True, "client_id": cid})

    @tool
    async def query_memories(
        query: str,
        client_id: str = "",
        search_all_accessible_clients: bool = False,
        top_k: int = 12,
    ) -> str:
        """Primary RAG tool for client memory: one vector retrieval, then (1) ``memories`` (full rows) and (2) ``answer`` (grounded synthesis with [1] citations via ``memory_rag_model`` in Client agent config).

        Required whenever the user asks about stored history, decisions, context, or “what we know” about a
        client. Pass client_id for one client, or search_all_accessible_clients=true for all accessible clients.
        """
        q = (query or "").strip()
        if not q:
            return "Error: query is required."
        tk = max(1, min(int(top_k), 25))
        if search_all_accessible_clients:
            allowed = await repo.list_client_ids_for_user(user_id)
            if not allowed:
                return "No accessible clients to search."
        else:
            cid = (client_id or "").strip()
            if not cid:
                return (
                    "Error: pass client_id to search one client, or set "
                    "search_all_accessible_clients=true to search all your clients."
                )
            if not await repo.assert_access(cid, user_id):
                return f"Access denied or unknown client_id `{cid}`."
            allowed = [cid]
        try:
            out = await memory_svc.memory_search_with_answer(
                q,
                top_k=tk,
                allowed_client_ids=allowed,
                model_config=_rag_cfg,
            )
        except RuntimeError as e:
            return f"Memory Q&A unavailable: {e}"
        except Exception as e:
            return f"Memory Q&A failed: {e}"
        return _json(out)

    return [
        list_clients,
        get_client,
        create_client,
        update_client,
        delete_client,
        query_memories,
    ]
