"""Postgres access for visual workflows."""
from datetime import datetime, timezone

from sqlalchemy import select

from lib.chat_models import CreateWorkflowRequest, UpdateWorkflowRequest
from lib.db import async_session_maker
from lib.models import Agent, Workflow
from lib.workflow_definition import DEFAULT_WORKFLOW_DEFINITION, validate_workflow_definition


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _to_dict(row: Workflow) -> dict:
    return {
        "id": row.id,
        "user_id": row.user_id,
        "name": row.name,
        "description": row.description,
        "slug": row.slug,
        "enabled": bool(row.enabled),
        "definition": row.definition or {},
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


class WorkflowRepo:
    async def list_for_user(self, user_id: str) -> list[dict]:
        async with async_session_maker() as session:
            result = await session.execute(
                select(Workflow)
                .where(Workflow.user_id == user_id)
                .order_by(Workflow.created_at.desc())
            )
            rows = list(result.scalars().all())
        return [_to_dict(r) for r in rows]

    async def get(self, workflow_id: str, user_id: str) -> dict | None:
        async with async_session_maker() as session:
            row = await session.get(Workflow, workflow_id)
            if row is None or row.user_id != user_id:
                return None
            return _to_dict(row)

    async def get_by_slug(self, slug: str, user_id: str) -> dict | None:
        async with async_session_maker() as session:
            result = await session.execute(
                select(Workflow)
                .where(Workflow.slug == slug, Workflow.user_id == user_id)
                .limit(1)
            )
            row = result.scalar_one_or_none()
            if row is None:
                return None
            return _to_dict(row)

    async def create(self, payload: CreateWorkflowRequest, user_id: str) -> dict:
        await self._assert_slug_available(payload.slug, user_id)
        definition = payload.definition if payload.definition is not None else DEFAULT_WORKFLOW_DEFINITION
        validate_workflow_definition(definition, require_sub_agents=False)
        await self._validate_sub_agents_in_definition(definition)
        row = Workflow(
            user_id=user_id,
            name=payload.name,
            description=payload.description,
            slug=payload.slug,
            enabled=payload.enabled,
            definition=definition,
            created_at=_now(),
            updated_at=_now(),
        )
        async with async_session_maker() as session:
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return _to_dict(row)

    async def update(
        self,
        workflow_id: str,
        payload: UpdateWorkflowRequest,
        user_id: str,
    ) -> dict | None:
        async with async_session_maker() as session:
            row = await session.get(Workflow, workflow_id)
            if row is None or row.user_id != user_id:
                return None

            if payload.definition is not None:
                validate_workflow_definition(payload.definition, require_sub_agents=False)
                await self._validate_sub_agents_in_definition(payload.definition)
                row.definition = payload.definition
            if payload.slug is not None and payload.slug != row.slug:
                await self._assert_slug_available(payload.slug, user_id)
                row.slug = payload.slug
            if payload.name is not None:
                row.name = payload.name
            if payload.description is not None:
                row.description = payload.description
            if payload.enabled is not None:
                row.enabled = payload.enabled

            row.updated_at = _now()
            await session.commit()
            await session.refresh(row)
            return _to_dict(row)

    async def delete(self, workflow_id: str, user_id: str) -> bool:
        async with async_session_maker() as session:
            row = await session.get(Workflow, workflow_id)
            if row is None or row.user_id != user_id:
                return False
            await session.delete(row)
            await session.commit()
            return True

    async def _assert_slug_available(self, slug: str, user_id: str) -> None:
        async with async_session_maker() as session:
            result = await session.execute(
                select(Workflow.id).where(
                    Workflow.user_id == user_id,
                    Workflow.slug == slug,
                )
            )
            if result.scalar_one_or_none():
                raise ValueError("A workflow with this slug already exists")

    async def _validate_sub_agents_in_definition(self, definition: dict) -> None:
        nodes = definition.get("nodes") or []
        sub_ids = [
            str(n.get("sub_agent_id"))
            for n in nodes
            if isinstance(n, dict) and n.get("type") == "sub_agent" and n.get("sub_agent_id")
        ]
        if not sub_ids:
            return
        async with async_session_maker() as session:
            result = await session.execute(
                select(Agent.id, Agent.enabled).where(Agent.id.in_(sub_ids))
            )
            rows = result.all()
            enabled_ids = {r[0] for r in rows if bool(r[1])}
        missing = [aid for aid in sub_ids if aid not in enabled_ids]
        if missing:
            raise ValueError(f"Sub-agents must exist and be enabled: {', '.join(missing)}")
