"""Integration tests for /chat routes — Firestore and auth are mocked."""
import pytest
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient, ASGITransport
from datetime import datetime, timezone

from api.main import app

NOW = datetime.now(timezone.utc)

FAKE_CONV = {
    "id": "conv-1",
    "user_id": "user-123",
    "title": "Hello",
    "created_at": NOW,
    "updated_at": NOW,
}

HEADERS = {"Authorization": "Bearer test-token"}


@pytest.mark.asyncio
async def test_list_agents():
    fake_agents = [{"id": "seo_brief", "name": "SEO Brief", "enabled": False}]
    with patch("api.routes.chat.AgentRepo") as MockRepo, patch(
        "api.routes.chat.OrchestratorAgentRepo"
    ) as MockOrchRepo:
        MockRepo.return_value.list_agents = AsyncMock(return_value=fake_agents)
        MockOrchRepo.return_value.list_for_user = AsyncMock(return_value=[])
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/chat/agents", headers=HEADERS)
    assert response.status_code == 200
    data = response.json()
    assert any(a["id"] == "seo_brief" for a in data)


@pytest.mark.asyncio
async def test_create_conversation():
    with patch("api.routes.chat.ChatRepo") as MockRepo:
        instance = MockRepo.return_value
        instance.create_conversation = AsyncMock(return_value=FAKE_CONV)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/chat/conversations", headers=HEADERS)

    assert response.status_code == 200
    assert response.json()["id"] == "conv-1"


@pytest.mark.asyncio
async def test_list_conversations():
    with patch("api.routes.chat.ChatRepo") as MockRepo:
        instance = MockRepo.return_value
        instance.list_conversations = AsyncMock(return_value={"items": [FAKE_CONV], "next_cursor": None})

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/chat/conversations", headers=HEADERS)

    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 1


@pytest.mark.asyncio
async def test_get_messages_returns_404_for_missing_conversation():
    with patch("api.routes.chat.ChatRepo") as MockRepo:
        instance = MockRepo.return_value
        instance.get_conversation = AsyncMock(return_value=None)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/chat/conversations/missing/messages", headers=HEADERS)

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_delete_conversation():
    with patch("api.routes.chat.ChatRepo") as MockRepo:
        instance = MockRepo.return_value
        instance.get_conversation = AsyncMock(return_value=FAKE_CONV)
        instance.delete_conversation = AsyncMock()

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.delete("/chat/conversations/conv-1", headers=HEADERS)

    assert response.status_code == 204
