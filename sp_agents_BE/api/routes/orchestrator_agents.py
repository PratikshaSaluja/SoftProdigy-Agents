"""Parent orchestrator agent CRUD routes."""
from fastapi import APIRouter, Depends, HTTPException

from api.dependencies import get_current_user
from lib.chat_models import CreateOrchestratorAgentRequest, UpdateOrchestratorAgentRequest
from lib.orchestrator_agent_repo import OrchestratorAgentRepo

router = APIRouter(prefix="/orchestrator-agents", tags=["orchestrator-agents"])


@router.get("")
async def list_orchestrator_agents(user_id: str = Depends(get_current_user)) -> list[dict]:
    return await OrchestratorAgentRepo().list_for_user(user_id)


@router.post("", status_code=201)
async def create_orchestrator_agent(
    payload: CreateOrchestratorAgentRequest,
    user_id: str = Depends(get_current_user),
) -> dict:
    try:
        return await OrchestratorAgentRepo().create(payload, user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/slug/{slug}")
async def get_orchestrator_agent_by_slug(
    slug: str,
    user_id: str = Depends(get_current_user),
) -> dict:
    row = await OrchestratorAgentRepo().get_by_slug(slug, user_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    return row


@router.patch("/{orchestrator_id}")
async def update_orchestrator_agent(
    orchestrator_id: str,
    payload: UpdateOrchestratorAgentRequest,
    user_id: str = Depends(get_current_user),
) -> dict:
    try:
        row = await OrchestratorAgentRepo().update(orchestrator_id, payload, user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if row is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    return row


@router.delete("/{orchestrator_id}", status_code=204)
async def delete_orchestrator_agent(
    orchestrator_id: str,
    user_id: str = Depends(get_current_user),
) -> None:
    ok = await OrchestratorAgentRepo().delete(orchestrator_id, user_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Agent not found")
