"""Unit tests for OrchestratorAgentRepo validation and creation."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from lib.chat_models import CreateOrchestratorAgentRequest
from lib.orchestrator_agent_repo import OrchestratorAgentRepo


def _session_cm(session):
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=session)
    cm.__aexit__ = AsyncMock(return_value=None)
    return cm


@pytest.mark.asyncio
async def test_validate_sub_agents_raises_for_missing_or_disabled() -> None:
    session = AsyncMock()
    session.execute = AsyncMock(return_value=SimpleNamespace(all=lambda: [("canva", True)]))
    with patch("lib.orchestrator_agent_repo.async_session_maker", return_value=_session_cm(session)):
        repo = OrchestratorAgentRepo()
        with pytest.raises(ValueError):
            await repo._validate_sub_agents(["canva", "microsoft"])  # noqa: SLF001


@pytest.mark.asyncio
async def test_create_orchestrator_agent_returns_row_dict() -> None:
    session = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    with patch("lib.orchestrator_agent_repo.async_session_maker", return_value=_session_cm(session)):
        repo = OrchestratorAgentRepo()
        repo._validate_sub_agents = AsyncMock(return_value=None)  # noqa: SLF001
        repo._assert_slug_available = AsyncMock(return_value=None)  # noqa: SLF001
        payload = CreateOrchestratorAgentRequest(
            name="Birthday Agent",
            description="Canva then Teams",
            slug="birthday-agent",
            system_prompt="Decide and execute",
            sub_agent_ids=["canva", "microsoft"],
            enabled=True,
            chat_model_provider="openai",
            model_name="gpt-4o-mini",
        )

        out = await repo.create(payload, "user-1")

    assert out["name"] == "Birthday Agent"
    assert out["slug"] == "birthday-agent"
    assert out["sub_agent_ids"] == ["canva", "microsoft"]
