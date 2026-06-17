"""Integration tests for /orchestrator-agents routes."""
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from api.main import app

HEADERS = {"Authorization": "Bearer test-token"}


@pytest.mark.asyncio
async def test_list_orchestrator_agents():
    fake_rows = [{"id": "orch-1", "name": "Birthday Agent", "slug": "birthday-agent"}]
    with patch("api.routes.orchestrator_agents.OrchestratorAgentRepo") as MockRepo:
        MockRepo.return_value.list_for_user = AsyncMock(return_value=fake_rows)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/orchestrator-agents", headers=HEADERS)
    assert response.status_code == 200
    assert response.json()[0]["id"] == "orch-1"


@pytest.mark.asyncio
async def test_create_orchestrator_agents_returns_201():
    payload = {
        "name": "Birthday Agent",
        "description": "Canva then Teams",
        "slug": "birthday-agent",
        "system_prompt": "Choose and run sub-agents.",
        "sub_agent_ids": ["canva", "microsoft"],
        "enabled": True,
        "chat_model_provider": "openai",
        "model_name": "gpt-4o-mini",
    }
    with patch("api.routes.orchestrator_agents.OrchestratorAgentRepo") as MockRepo:
        MockRepo.return_value.create = AsyncMock(return_value={"id": "orch-1", **payload})
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/orchestrator-agents", headers=HEADERS, json=payload)
    assert response.status_code == 201
    assert response.json()["slug"] == "birthday-agent"
