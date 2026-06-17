"""Unit tests for WorkflowRepo."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from lib.chat_models import CreateWorkflowRequest
from lib.workflow_repo import WorkflowRepo


def _session_cm(session):
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=session)
    cm.__aexit__ = AsyncMock(return_value=None)
    return cm


@pytest.mark.asyncio
async def test_create_workflow_returns_row_dict() -> None:
    session = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    with patch("lib.workflow_repo.async_session_maker", return_value=_session_cm(session)):
        repo = WorkflowRepo()
        repo._assert_slug_available = AsyncMock(return_value=None)  # noqa: SLF001
        repo._validate_sub_agents_in_definition = AsyncMock(return_value=None)  # noqa: SLF001
        payload = CreateWorkflowRequest(
            name="Content pipeline",
            description="Canva then Microsoft",
            slug="content-pipeline",
            enabled=True,
        )
        out = await repo.create(payload, "user-1")

    assert out["name"] == "Content pipeline"
    assert out["slug"] == "content-pipeline"
    assert out["definition"]["nodes"][0]["type"] == "input"


@pytest.mark.asyncio
async def test_validate_sub_agents_raises_for_missing() -> None:
    session = AsyncMock()
    session.execute = AsyncMock(return_value=SimpleNamespace(all=lambda: [("canva", True)]))
    with patch("lib.workflow_repo.async_session_maker", return_value=_session_cm(session)):
        repo = WorkflowRepo()
        definition = {
            "nodes": [
                {"id": "n1", "type": "sub_agent", "sub_agent_id": "canva"},
                {"id": "n2", "type": "sub_agent", "sub_agent_id": "missing"},
            ],
            "edges": [],
        }
        with pytest.raises(ValueError, match="enabled"):
            await repo._validate_sub_agents_in_definition(definition)  # noqa: SLF001
