"""Chat API routes — conversations, messages, and SSE streaming."""
import json as _json
import logging
import os
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from agents.registry import get_orchestrator_runner, get_runner
from api.dependencies import get_current_user
from lib.agent_router import resolve_agent_for_message
from lib.agent_repo import AgentRepo
from lib.client_repo import ClientRepo
from lib.orchestrator_agent_repo import OrchestratorAgentRepo
from lib.chat_models import (
    SendMessageRequest,
    UpdateAgentRequest,
    UpdateTitleRequest,
)
from lib.chat_repo import ChatRepo
from lib.microsoft_auth import get_microsoft_access_token

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])

# User+assistant turns to pass into the agent (each turn is up to 2 messages).
_MAX_HISTORY_PAIRS = 3


def _google_access_token_from_request(request: Request, body: SendMessageRequest) -> str | None:
    """Prefer X-Google-Token header; fall back to JSON body (more reliable behind some proxies)."""
    raw = request.headers.get("x-google-token")
    if raw:
        s = raw.strip()
        if s:
            return s
    if body.google_access_token:
        s = body.google_access_token.strip()
        if s:
            return s
    return None


async def _microsoft_access_token_from_request(request: Request, body: SendMessageRequest) -> str | None:
    """Prefer X-Microsoft-Token header; fall back to JSON body, then to environment variable or OAuth fetch."""
    raw = request.headers.get("x-microsoft-token")
    if raw:
        s = raw.strip()
        if s:
            return s
    if body.microsoft_access_token:
        s = body.microsoft_access_token.strip()
        if s:
            return s
    
    # Dynamically fetch (and cache) token via Client Credentials, or fallback to legacy .env var
    return await get_microsoft_access_token()


def _asana_access_token_from_env() -> str | None:
    """Bearer token for Asana REST API (set ASANA_ACCESS_TOKEN on the server)."""
    raw = os.environ.get("ASANA_ACCESS_TOKEN") or ""
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    return s or None


def _ghl_private_integration_token_from_env() -> str | None:
    """HighLevel Private Integration Token (PIT) for the hosted MCP bridge."""
    for key in ("GHL_PRIVATE_INTEGRATION_TOKEN", "GHL_PIT", "HIGHLEVEL_PIT"):
        raw = os.environ.get(key) or ""
        s = raw.strip()
        if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
            s = s[1:-1].strip()
        if s:
            return s
    return None


def _ghl_location_id_from_env() -> str | None:
    """Default HighLevel location (sub-account) id; optional MCP header."""
    raw = os.environ.get("GHL_LOCATION_ID") or os.environ.get("HIGHLEVEL_LOCATION_ID") or ""
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    return s or None


def _semrush_api_key_from_env() -> str | None:
    """Semrush Standard/Trends API key for MCP (``Authorization: Apikey …``)."""
    raw = os.environ.get("SEMRUSH_API_KEY") or ""
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    return s or None


from lib.canva_oauth_repo import resolve_canva_access_token
# ---------------------------------------------------------------------------
# Agents (catalog in Firestore collection `agents`)
# ---------------------------------------------------------------------------


def _serialize_agent(doc: dict) -> dict:
    """Expose agent documents to the client (enable/disable, slug, icon, LLM config)."""
    aid = doc.get("id", "")
    cfg = doc.get("config")
    if not isinstance(cfg, dict):
        cfg = {}
    return {
        "id": aid,
        "type": "sub_agent",
        "name": doc.get("name", ""),
        "description": doc.get("description", ""),
        "enabled": bool(doc.get("enabled", True)),
        "slug": doc.get("slug") or aid,
        "icon": doc.get("icon") or "bot",
        "sort_order": doc.get("sort_order"),
        "config": {
            "chat_model_provider": cfg.get("chat_model_provider") or "claude",
            "model_name": cfg.get("model_name") or "",
        },
    }


@router.get("/agents")
async def list_agents(uid: str = Depends(get_current_user)) -> list[dict]:
    rows = await AgentRepo().list_agents()
    out = [_serialize_agent(d) for d in rows]
    orchestrators = await OrchestratorAgentRepo().list_for_user(uid)
    out.extend(
        {
            "id": f"orch:{row['id']}",
            "type": "orchestrator",
            "name": row.get("name") or "Agent",
            "description": row.get("description") or "",
            "enabled": bool(row.get("enabled", True)),
            "slug": row.get("slug") or row.get("id"),
            "icon": "bot",
            "sort_order": -10,
            "config": row.get("config") or {},
        }
        for row in orchestrators
    )
    return out


@router.get("/agents/slug/{slug}")
async def get_agent_by_slug(slug: str, _uid: str = Depends(get_current_user)) -> dict:
    doc = await AgentRepo().get_agent_by_slug(slug)
    if doc is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    return _serialize_agent(doc)


@router.patch("/agents/{agent_id}")
async def update_agent(
    agent_id: str,
    body: UpdateAgentRequest,
    _uid: str = Depends(get_current_user),
) -> dict:
    """Update agent enabled flag and/or LLM config in Firestore (`agents` collection)."""
    updated = await AgentRepo().patch_agent(
        agent_id,
        enabled=body.enabled,
        chat_model_provider=body.chat_model_provider,
        model_name=body.model_name,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    return _serialize_agent(updated)


# ---------------------------------------------------------------------------
# Conversations
# ---------------------------------------------------------------------------


@router.get("/conversations")
async def list_conversations(
    uid: str = Depends(get_current_user),
    limit: int = Query(10, ge=1, le=50),
    cursor: str | None = Query(None),
) -> dict:
    return await ChatRepo().list_conversations(uid, limit=limit, cursor=cursor)


@router.post("/conversations")
async def create_conversation(uid: str = Depends(get_current_user)) -> dict:
    return await ChatRepo().create_conversation(uid, "New conversation")


@router.patch("/conversations/{conversation_id}")
async def update_conversation(
    conversation_id: str,
    body: UpdateTitleRequest,
    uid: str = Depends(get_current_user),
) -> dict:
    repo = ChatRepo()
    conv = await repo.get_conversation(conversation_id, uid)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    await repo.update_conversation(conversation_id, title=body.title)
    return {"ok": True}


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: str,
    uid: str = Depends(get_current_user),
) -> None:
    repo = ChatRepo()
    conv = await repo.get_conversation(conversation_id, uid)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    await repo.delete_conversation(conversation_id)


@router.delete("/conversations", status_code=204)
async def delete_all_conversations(
    uid: str = Depends(get_current_user),
) -> None:
    repo = ChatRepo()
    await repo.delete_all_conversations(uid)


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------


@router.get("/conversations/{conversation_id}/messages")
async def list_messages(
    conversation_id: str,
    uid: str = Depends(get_current_user),
) -> list[dict]:
    repo = ChatRepo()
    conv = await repo.get_conversation(conversation_id, uid)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return await repo.list_messages(conversation_id)


@router.post("/conversations/{conversation_id}/messages")
async def send_message(
    conversation_id: str,
    body: SendMessageRequest,
    request: Request,
    uid: str = Depends(get_current_user),
) -> StreamingResponse:
    repo = ChatRepo()
    conv = await repo.get_conversation(conversation_id, uid)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    google_token = _google_access_token_from_request(request, body)
    has_google_token = bool(google_token)
    microsoft_token = await _microsoft_access_token_from_request(request, body)
    has_microsoft_token = bool(microsoft_token)
    asana_token = _asana_access_token_from_env()
    has_asana_token = bool(asana_token)
    ghl_pit = _ghl_private_integration_token_from_env()
    ghl_location_id = _ghl_location_id_from_env()
    has_ghl_token = bool(ghl_pit)
    semrush_api_key = _semrush_api_key_from_env()
    has_semrush_key = bool(semrush_api_key)
    canva_token = await resolve_canva_access_token(
        uid,
        header_token=request.headers.get("x-canva-token"),
        body_token=body.canva_access_token,
    )
    has_canva_token = bool(canva_token)
    requested = (body.agent_id or "").strip()
    if not requested:
        raise HTTPException(status_code=400, detail="agent_id is required")

    if requested == "auto":
        catalog = await AgentRepo().list_agents()
        effective_agent_id = await resolve_agent_for_message(
            body.content,
            has_google=has_google_token,
            has_microsoft=has_microsoft_token,
            has_asana=has_asana_token,
            has_ghl=has_ghl_token,
            has_semrush=has_semrush_key,
            has_canva=has_canva_token,
            agents_catalog=catalog,
        )
        logger.info(
            "send_message auto_route -> %s (has_google=%s has_asana=%s has_ghl=%s has_semrush=%s has_canva=%s)",
            effective_agent_id,
            has_google_token,
            has_asana_token,
            has_ghl_token,
            has_semrush_key,
            has_canva_token,
        )
    else:
        effective_agent_id = requested

    logger.info(
        "send_message agent_id=%r effective=%r has_google_token=%s has_microsoft_token=%s has_asana_env_token=%s "
        "has_ghl_env_token=%s has_semrush_env_key=%s has_canva_token=%s",
        requested,
        effective_agent_id,
        has_google_token,
        has_microsoft_token,
        has_asana_token,
        has_ghl_token,
        has_semrush_key,
        has_canva_token,
    )

    canva_brand_kit_id: str | None = None
    sel = (body.selected_client_id or "").strip()
    if sel and effective_agent_id in ("client_agent", "canva"):
        cr = ClientRepo()
        if await cr.assert_access(sel, uid):
            row = await cr.get(sel, uid)
            if row:
                if effective_agent_id == "canva":
                    integrations = row.get("integrations") or {}
                    if isinstance(integrations, dict):
                        bid = str(integrations.get("canva_brand_kit_id") or "").strip()
                        if bid:
                            canva_brand_kit_id = bid

    if effective_agent_id.startswith("orch:"):
        orch_repo = OrchestratorAgentRepo()
        orch_id = effective_agent_id.split(":", 1)[1]
        orch_doc = await orch_repo.get(orch_id, uid)
        if orch_doc is None:
            raise HTTPException(status_code=400, detail=f"Unknown agent: {effective_agent_id}")
        if not orch_doc.get("enabled", True):
            raise HTTPException(status_code=400, detail="This agent is disabled.")
        raw_cfg = orch_doc.get("config")
        model_config: dict = raw_cfg if isinstance(raw_cfg, dict) else {}
        sub_agent_ids = [str(x) for x in (orch_doc.get("sub_agent_ids") or [])]
        catalog = await AgentRepo().list_agents()
        model_cfg_by_id: dict[str, dict] = {}
        for row in catalog:
            rid = str(row.get("id") or "")
            cfg = row.get("config")
            if rid and isinstance(cfg, dict):
                model_cfg_by_id[rid] = cfg
        runner = get_orchestrator_runner(
            orchestrator_name=str(orch_doc.get("name") or "orchestrator_agent"),
            system_prompt=str(orch_doc.get("system_prompt") or "You orchestrate sub-agents."),
            sub_agent_ids=sub_agent_ids,
            sub_agent_model_config=model_cfg_by_id,
            google_access_token=google_token,
            microsoft_access_token=microsoft_token,
            asana_access_token=asana_token,
            ghl_private_integration_token=ghl_pit,
            ghl_location_id=ghl_location_id,
            semrush_api_key=semrush_api_key,
            canva_access_token=canva_token,
            canva_brand_kit_id=canva_brand_kit_id,
            user_id=uid,
            model_config=model_config,
        )
    else:
        agent_doc = await AgentRepo().get_agent(effective_agent_id)
        if agent_doc is None:
            raise HTTPException(status_code=400, detail=f"Unknown agent: {effective_agent_id}")
        if not agent_doc.get("enabled", True):
            raise HTTPException(status_code=400, detail="This agent is disabled.")

        raw_cfg = agent_doc.get("config")
        model_config = raw_cfg if isinstance(raw_cfg, dict) else {}
        runner = get_runner(
            effective_agent_id,
            google_access_token=google_token,
            microsoft_access_token=microsoft_token,
            asana_access_token=asana_token,
            ghl_private_integration_token=ghl_pit,
            ghl_location_id=ghl_location_id,
            semrush_api_key=semrush_api_key,
            canva_access_token=canva_token,
            canva_brand_kit_id=canva_brand_kit_id,
            user_id=uid,
            model_config=model_config,
        )
    if runner is None:
        if effective_agent_id == "client_agent":
            raise HTTPException(
                status_code=500,
                detail="Client agent could not be initialized.",
            )
        if effective_agent_id in ("sheets", "google_docs") and not has_google_token:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Google access token required for the Sheets or Google Docs agent. "
                    "Please sign in with Google."
                ),
            )
        if effective_agent_id == "microsoft" and not has_microsoft_token:
            logger.warning("Microsoft agent initialization failed: microsoft_access_token is missing.")
            raise HTTPException(
                status_code=400,
                detail=(
                    "Microsoft access token required for the Microsoft agent. "
                    "Please sign in with Microsoft."
                ),
            )
        if effective_agent_id == "asana" and not has_asana_token:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Asana agent is not configured: set ASANA_ACCESS_TOKEN in the API server environment."
                ),
            )
        if effective_agent_id == "ghl" and not has_ghl_token:
            raise HTTPException(
                status_code=503,
                detail=(
                    "HighLevel agent is not configured: set GHL_PIT (Private Integration Token) "
                    "or GHL_PRIVATE_INTEGRATION_TOKEN on the API server. "
                    "See https://marketplace.gohighlevel.com/docs/other/mcp/"
                ),
            )
        if effective_agent_id == "semrush" and not has_semrush_key:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Semrush agent is not configured: set SEMRUSH_API_KEY on the API server. "
                    "See https://developer.semrush.com/api/introduction/semrush-mcp/"
                ),
            )
        if effective_agent_id == "canva" and not has_canva_token:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Canva is not connected. Click Connect Canva in chat, or set "
                    "CANVA_ACCESS_TOKEN on the API server. "
                    "See https://www.canva.dev/docs/connect/creating-integrations/"
                ),
            )
        raise HTTPException(status_code=400, detail=f"Unknown agent: {effective_agent_id}")

    user_message = body.content
    
    from datetime import datetime
    today_str = datetime.now().strftime('%Y-%m-%d (%A, %B %d, %Y)')
    user_message = f"[System Context: Today's exact date is {today_str}. Please use this when checking current events, birthdays, or any date-related logic.]\n\n" + user_message

    if sel and effective_agent_id == "client_agent":
        cr = ClientRepo()
        if await cr.assert_access(sel, uid):
            row = await cr.get(sel, uid)
            if row:
                label = str(row.get("name") or "").strip() or sel
                user_message = (
                    f"[Selected client context: «{label}» (client_id={sel}). "
                    "RAG: use query_memories for this client_id unless the user names another; "
                    "use CRM tools for directory changes.]\n\n"
                ) + user_message

    # Save user message (original text; context is only for the model)
    await repo.add_message(conversation_id, "user", body.content, None)

    # Prior messages only (exclude the user message just saved). Cap at last 3 turns (~6 msgs).
    all_messages = await repo.list_messages(conversation_id)
    prior = all_messages[:-1]
    max_msgs = _MAX_HISTORY_PAIRS * 2
    tail = prior[-max_msgs:] if len(prior) > max_msgs else prior
    history = [{"role": msg["role"], "content": str(msg["content"])} for msg in tail]

    # Auto-set title from first user message; persist the concrete agent used (not ``auto``)
    updates: dict = {"agent_id": effective_agent_id}
    if len(all_messages) == 1:
        updates["title"] = body.content[:50]
    await repo.update_conversation(conversation_id, **updates)

    return StreamingResponse(
        _stream_and_save(
            runner, user_message, history, repo, conversation_id, effective_agent_id
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _stream_and_save(
    runner: Any,
    user_message: str,
    history: list[dict],
    repo: ChatRepo,
    conversation_id: str,
    agent_id: str,
) -> AsyncIterator[str]:
    """Stream agent events to the client and persist the final response."""
    final_content: str | dict | None = None

    # Lets the UI show the concrete agent immediately when the user chose ``auto``.
    yield f"data: {_json.dumps({'type': 'meta', 'agent_id': agent_id})}\n\n"

    try:
        async for event in runner.stream(user_message, history=history):
            yield f"data: {_json.dumps(event)}\n\n"
            if event.get("type") == "result":
                final_content = event.get("data")
            elif event.get("type") == "error":
                final_content = event.get("message", "Agent error")
    except Exception as exc:
        error_event = {"type": "error", "message": str(exc)}
        yield f"data: {_json.dumps(error_event)}\n\n"
        final_content = str(exc)

    # Save the assistant's response to Firestore
    if final_content is not None:
        await repo.add_message(conversation_id, "assistant", final_content, agent_id)

    yield f"data: {_json.dumps({'type': 'done'})}\n\n"
