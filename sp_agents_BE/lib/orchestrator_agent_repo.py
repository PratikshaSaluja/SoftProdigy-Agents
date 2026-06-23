"""Postgres access for parent orchestrator agents."""
from datetime import datetime, timezone

from sqlalchemy import select

from lib.chat_models import CreateOrchestratorAgentRequest, UpdateOrchestratorAgentRequest
from lib.db import async_session_maker
from lib.models import Agent, OrchestratorAgent


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _to_dict(row: OrchestratorAgent) -> dict:
    return {
        "id": row.id,
        "user_id": row.user_id,
        "name": row.name,
        "description": row.description,
        "slug": row.slug,
        "system_prompt": row.system_prompt,
        "sub_agent_ids": list(row.sub_agent_ids or []),
        "enabled": bool(row.enabled),
        "config": row.config or {},
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


class OrchestratorAgentRepo:
    async def list_for_user(self, user_id: str) -> list[dict]:
        async with async_session_maker() as session:
            result = await session.execute(
                select(OrchestratorAgent)
                .where(OrchestratorAgent.user_id == user_id)
                .order_by(OrchestratorAgent.created_at.desc())
            )
            rows = list(result.scalars().all())
        return [_to_dict(r) for r in rows]

    async def get(self, orchestrator_id: str, user_id: str) -> dict | None:
        async with async_session_maker() as session:
            row = await session.get(OrchestratorAgent, orchestrator_id)
            if row is None or row.user_id != user_id:
                return None
            return _to_dict(row)

    async def get_by_slug(self, slug: str, user_id: str) -> dict | None:
        async with async_session_maker() as session:
            result = await session.execute(
                select(OrchestratorAgent)
                .where(
                    OrchestratorAgent.slug == slug,
                    OrchestratorAgent.user_id == user_id,
                )
                .limit(1)
            )
            row = result.scalar_one_or_none()
            if row is None:
                return None
            return _to_dict(row)

    async def create(self, payload: CreateOrchestratorAgentRequest, user_id: str) -> dict:
        await self._validate_sub_agents(payload.sub_agent_ids)
        await self._assert_slug_available(payload.slug, user_id)
        row = OrchestratorAgent(
            user_id=user_id,
            name=payload.name,
            description=payload.description,
            slug=payload.slug,
            system_prompt=payload.system_prompt,
            sub_agent_ids=payload.sub_agent_ids,
            enabled=payload.enabled,
            config={
                "chat_model_provider": payload.chat_model_provider,
                "model_name": payload.model_name,
            },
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
        orchestrator_id: str,
        payload: UpdateOrchestratorAgentRequest,
        user_id: str,
    ) -> dict | None:
        async with async_session_maker() as session:
            row = await session.get(OrchestratorAgent, orchestrator_id)
            if row is None or row.user_id != user_id:
                return None

            if payload.sub_agent_ids is not None:
                await self._validate_sub_agents(payload.sub_agent_ids)
                row.sub_agent_ids = payload.sub_agent_ids
            if payload.slug is not None and payload.slug != row.slug:
                await self._assert_slug_available(payload.slug, user_id)
                row.slug = payload.slug
            if payload.name is not None:
                row.name = payload.name
            if payload.description is not None:
                row.description = payload.description
            if payload.system_prompt is not None:
                row.system_prompt = payload.system_prompt
            if payload.enabled is not None:
                row.enabled = payload.enabled
            if payload.chat_model_provider is not None or payload.model_name is not None:
                cfg = dict(row.config or {})
                if payload.chat_model_provider is not None:
                    cfg["chat_model_provider"] = payload.chat_model_provider
                if payload.model_name is not None:
                    cfg["model_name"] = payload.model_name
                row.config = cfg

            row.updated_at = _now()
            await session.commit()
            await session.refresh(row)
            return _to_dict(row)

    async def delete(self, orchestrator_id: str, user_id: str) -> bool:
        async with async_session_maker() as session:
            row = await session.get(OrchestratorAgent, orchestrator_id)
            if row is None or row.user_id != user_id:
                return False
            await session.delete(row)
            await session.commit()
            return True

    async def _assert_slug_available(self, slug: str, user_id: str) -> None:
        async with async_session_maker() as session:
            result = await session.execute(
                select(OrchestratorAgent.id).where(
                    OrchestratorAgent.user_id == user_id,
                    OrchestratorAgent.slug == slug,
                )
            )
            if result.scalar_one_or_none():
                raise ValueError("An agent with this slug already exists")

    async def _validate_sub_agents(self, sub_agent_ids: list[str]) -> None:
        if not sub_agent_ids:
            raise ValueError("At least one sub-agent is required")
        async with async_session_maker() as session:
            result = await session.execute(
                select(Agent.id, Agent.enabled).where(Agent.id.in_(sub_agent_ids))
            )
            rows = result.all()
            enabled_ids = {r[0] for r in rows if bool(r[1])}
        missing = [aid for aid in sub_agent_ids if aid not in enabled_ids]
        if missing:
            raise ValueError(f"Sub-agents must exist and be enabled: {', '.join(missing)}")
