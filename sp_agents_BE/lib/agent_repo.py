"""Postgres access for the agents catalog."""
from typing import Any

from sqlalchemy import select

from lib.db import async_session_maker
from lib.models import Agent


def _agent_to_dict(row: Agent) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "slug": row.slug,
        "icon": row.icon,
        "enabled": row.enabled,
        "sort_order": row.sort_order,
        "config": row.config or {},
    }


class AgentRepo:
    async def list_agents(self) -> list[dict]:
        async with async_session_maker() as session:
            result = await session.execute(select(Agent))
            rows = list(result.scalars().all())
        rows.sort(
            key=lambda r: (
                r.sort_order is None,
                r.sort_order if r.sort_order is not None else 0,
                r.id,
            )
        )
        return [_agent_to_dict(r) for r in rows]

    async def get_agent(self, agent_id: str) -> dict | None:
        async with async_session_maker() as session:
            row = await session.get(Agent, agent_id)
            if row is None:
                return None
            return _agent_to_dict(row)

    async def get_agent_by_slug(self, slug: str) -> dict | None:
        async with async_session_maker() as session:
            stmt = select(Agent).where(Agent.slug == slug).limit(1)
            result = await session.execute(stmt)
            row = result.scalar_one_or_none()
            if row is None:
                return None
            return _agent_to_dict(row)

    async def set_agent_enabled(self, agent_id: str, enabled: bool) -> dict | None:
        return await self.patch_agent(agent_id, enabled=enabled)

    async def patch_agent(
        self,
        agent_id: str,
        *,
        enabled: bool | None = None,
        chat_model_provider: str | None = None,
        model_name: str | None = None,
    ) -> dict | None:
        async with async_session_maker() as session:
            row = await session.get(Agent, agent_id)
            if row is None:
                return None
            if enabled is not None:
                row.enabled = bool(enabled)
            config = dict(row.config or {})
            if chat_model_provider is not None:
                raw = chat_model_provider.strip().lower()
                if raw in ("chatgpt", "openai"):
                    norm = "openai"
                elif raw in ("anthropic", "claude"):
                    norm = "claude"
                else:
                    norm = "claude"
                config["chat_model_provider"] = norm
            if model_name is not None:
                config["model_name"] = model_name.strip()
            if chat_model_provider is not None or model_name is not None:
                row.config = config
            await session.commit()
            await session.refresh(row)
            return _agent_to_dict(row)
