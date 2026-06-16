"""Memory write and search routes."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from api.dependencies import get_current_user
from lib.client_models import MemoryRagRequest, MemorySearchRequest, MemoryWrite
from lib.agent_repo import AgentRepo
from lib.client_repo import ClientRepo
from lib.memory_service import MemoryService

router = APIRouter(prefix="/memories", tags=["memories"])


@router.post("", status_code=201)
async def write_memory(
    request: Request,
    payload: MemoryWrite,
    user_id: str = Depends(get_current_user),
) -> dict:
    if not await ClientRepo().assert_access(payload.client_id, user_id):
        raise HTTPException(status_code=403, detail="Access denied")
    # Body is validated before this runs; merge header token so Google sources work without putting the
    # token in JSON (same pattern as chat).
    header_token = (request.headers.get("x-google-token") or "").strip()
    body_token = (payload.google_access_token or "").strip()
    merged = (header_token or body_token) or None
    payload = payload.model_copy(update={"google_access_token": merged})
    if payload.source_kind in ("google_sheet", "google_doc") and not (
        payload.google_access_token or ""
    ).strip():
        raise HTTPException(
            status_code=400,
            detail=(
                "Google access token required for Sheets/Docs: sign in with Google in the app, "
                "or send X-Google-Token on the request."
            ),
        )
    try:
        return await MemoryService().write(payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/client/{client_id}")
async def list_memories(
    client_id: str,
    limit: int = 50,
    user_id: str = Depends(get_current_user),
) -> list[dict]:
    if not await ClientRepo().assert_access(client_id, user_id):
        raise HTTPException(status_code=403, detail="Access denied")
    return await MemoryService().list_for_client(client_id, limit=limit)


@router.delete("/client/{client_id}/memory/{memory_id}", status_code=204)
async def delete_memory(
    client_id: str,
    memory_id: str,
    user_id: str = Depends(get_current_user),
) -> Response:
    if not await ClientRepo().assert_access(client_id, user_id):
        raise HTTPException(status_code=403, detail="Access denied")
    ok = await MemoryService().delete(client_id, memory_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Memory not found")
    return Response(status_code=204)


@router.post("/search")
async def search_memories(
    payload: MemorySearchRequest,
    user_id: str = Depends(get_current_user),
) -> list[dict]:
    if payload.all_accessible_clients:
        allowed = await ClientRepo().list_client_ids_for_user(user_id)
        if not allowed:
            return []
    else:
        cid = (payload.client_id or "").strip()
        if not await ClientRepo().assert_access(cid, user_id):
            raise HTTPException(status_code=403, detail="Access denied")
        allowed = [cid]

    return await MemoryService().search(
        payload.query,
        top_k=payload.top_k,
        allowed_client_ids=allowed,
    )


@router.post("/rag")
async def rag_memories(
    payload: MemoryRagRequest,
    user_id: str = Depends(get_current_user),
) -> dict:
    """Semantic retrieval + LLM-grounded answer (RAG). Requires ``OPENAI_API_KEY``."""
    if payload.all_accessible_clients:
        allowed = await ClientRepo().list_client_ids_for_user(user_id)
        if not allowed:
            return {
                "answer": "You have no accessible clients; nothing to search.",
                "sources": [],
                "retrieval_count": 0,
            }
    else:
        cid = (payload.client_id or "").strip()
        if not await ClientRepo().assert_access(cid, user_id):
            raise HTTPException(status_code=403, detail="Access denied")
        allowed = [cid]

    agent_doc = await AgentRepo().get_agent("client_agent")
    raw_cfg = agent_doc.get("config") if agent_doc else None
    rag_model_cfg = raw_cfg if isinstance(raw_cfg, dict) else None

    try:
        return await MemoryService().rag_answer(
            payload.query,
            top_k=payload.top_k,
            allowed_client_ids=allowed,
            model_config=rag_model_cfg,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"RAG synthesis failed: {e}",
        ) from e
