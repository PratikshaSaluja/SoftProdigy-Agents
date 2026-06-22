"""Workflow CRUD and execution routes."""
import asyncio
import json as _json
import os
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from api.dependencies import get_current_user
from api.routes.chat import (
    _asana_access_token_from_env,
    _ghl_location_id_from_env,
    _ghl_private_integration_token_from_env,
    _google_access_token_from_request,
    _microsoft_access_token_from_request,
    _semrush_api_key_from_env,
)
from lib.canva_oauth_repo import resolve_canva_access_token
from lib.agent_repo import AgentRepo
from lib.chat_models import CreateWorkflowRequest, ExecuteWorkflowRequest, UpdateWorkflowRequest
from lib.sub_agent_invoker import SubAgentInvoker
from lib.workflow_repo import WorkflowRepo
from lib.workflow_runner import WorkflowRunner

router = APIRouter(prefix="/workflows", tags=["workflows"])


@router.get("")
async def list_workflows(user_id: str = Depends(get_current_user)) -> list[dict]:
    return await WorkflowRepo().list_for_user(user_id)


@router.post("", status_code=201)
async def create_workflow(
    payload: CreateWorkflowRequest,
    user_id: str = Depends(get_current_user),
) -> dict:
    try:
        return await WorkflowRepo().create(payload, user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/slug/{slug}")
async def get_workflow_by_slug(
    slug: str,
    user_id: str = Depends(get_current_user),
) -> dict:
    row = await WorkflowRepo().get_by_slug(slug, user_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return row


@router.patch("/{workflow_id}")
async def update_workflow(
    workflow_id: str,
    payload: UpdateWorkflowRequest,
    user_id: str = Depends(get_current_user),
) -> dict:
    try:
        row = await WorkflowRepo().update(workflow_id, payload, user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if row is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return row


@router.delete("/{workflow_id}", status_code=204)
async def delete_workflow(
    workflow_id: str,
    user_id: str = Depends(get_current_user),
) -> None:
    ok = await WorkflowRepo().delete(workflow_id, user_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Workflow not found")


async def _event_generator(
    request: Request,
    runner: WorkflowRunner,
    user_input: str,
    *,
    target_node_id: str | None = None,
) -> AsyncIterator[str]:
    async def should_stop() -> bool:
        return await request.is_disconnected()

    try:
        async for event in runner.stream(
            user_input,
            target_node_id=target_node_id,
            should_stop=should_stop,
        ):
            yield f"data: {_json.dumps(event)}\n\n"
            if await request.is_disconnected():
                break
    except asyncio.CancelledError:
        return


@router.post("/{workflow_id}/execute")
async def execute_workflow(
    workflow_id: str,
    body: ExecuteWorkflowRequest,
    request: Request,
    user_id: str = Depends(get_current_user),
) -> StreamingResponse:
    row = await WorkflowRepo().get(workflow_id, user_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    if not row.get("enabled", True):
        raise HTTPException(status_code=400, detail="This workflow is disabled.")

    user_input = (body.input or "").strip()
    if not user_input:
        raise HTTPException(status_code=400, detail="input is required")

    definition = row.get("definition") or {}
    try:
        from lib.workflow_definition import validate_workflow_definition

        validate_workflow_definition(definition, require_sub_agents=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    google_token = _google_access_token_from_request(request, body)  # type: ignore[arg-type]
    microsoft_token = _microsoft_access_token_from_request(request, body)  # type: ignore[arg-type]
    asana_token = _asana_access_token_from_env()
    ghl_pit = _ghl_private_integration_token_from_env()
    ghl_location_id = _ghl_location_id_from_env()
    semrush_api_key = _semrush_api_key_from_env()
    canva_token = await resolve_canva_access_token(
        user_id,
        header_token=request.headers.get("x-canva-token"),
        body_token=body.canva_access_token,
    )

    catalog = await AgentRepo().list_agents()
    model_cfg_by_id: dict[str, dict] = {}
    for agent_row in catalog:
        rid = str(agent_row.get("id") or "")
        cfg = agent_row.get("config")
        if rid and isinstance(cfg, dict):
            model_cfg_by_id[rid] = cfg

    invoker = SubAgentInvoker(
        google_access_token=google_token,
        microsoft_access_token=microsoft_token,
        asana_access_token=asana_token,
        ghl_private_integration_token=ghl_pit,
        ghl_location_id=ghl_location_id,
        semrush_api_key=semrush_api_key,
        canva_access_token=canva_token,
        canva_brand_kit_id=None,
        user_id=user_id,
    )
    runner = WorkflowRunner(
        workflow_name=str(row.get("name") or "workflow"),
        definition=row.get("definition") or {},
        invoker=invoker,
        sub_agent_model_config=model_cfg_by_id,
    )

    return StreamingResponse(
        _event_generator(request, runner, user_input, target_node_id=body.node_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
