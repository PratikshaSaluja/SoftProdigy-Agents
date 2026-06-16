"""Route tests for /memories — MemoryService and ClientRepo are mocked."""
import pytest
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient, ASGITransport
from api.main import app


@pytest.fixture
def mock_svc():
    with patch("api.routes.memories.MemoryService") as MockSvc:
        instance = AsyncMock()
        MockSvc.return_value = instance
        yield instance


@pytest.fixture
def mock_access_ok():
    with patch("api.routes.memories.ClientRepo") as MockRepo:
        instance = AsyncMock()
        instance.assert_access = AsyncMock(return_value=True)
        MockRepo.return_value = instance
        yield instance


@pytest.fixture
def mock_access_denied():
    with patch("api.routes.memories.ClientRepo") as MockRepo:
        instance = AsyncMock()
        instance.assert_access = AsyncMock(return_value=False)
        MockRepo.return_value = instance
        yield instance


@pytest.mark.asyncio
async def test_write_memory(mock_svc, mock_access_ok):
    mock_svc.write.return_value = {
        "id": "mem-1", "client_id": "client-1", "type": "context",
        "source_ref": "Client is behind.", "agent_id": "manual",
        "tags": [], "source": "manual",
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post(
            "/memories",
            json={
                "client_id": "client-1",
                "source_kind": "text",
                "source_ref": "Client is behind.",
            },
            headers={"Authorization": "Bearer test-token"},
        )
    assert resp.status_code == 201
    assert resp.json()["id"] == "mem-1"


@pytest.mark.asyncio
async def test_write_memory_access_denied(mock_svc, mock_access_denied):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post(
            "/memories",
            json={
                "client_id": "other-client",
                "source_kind": "text",
                "source_ref": "x",
            },
            headers={"Authorization": "Bearer test-token"},
        )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_list_memories(mock_svc, mock_access_ok):
    mock_svc.list_for_client.return_value = [
        {"id": "mem-1", "client_id": "client-1", "type": "insight",
         "content": "Some insight.", "agent_id": "manual", "tags": [], "source": "manual"},
    ]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get(
            "/memories/client/client-1",
            headers={"Authorization": "Bearer test-token"},
        )
    assert resp.status_code == 200
    assert len(resp.json()) == 1


@pytest.mark.asyncio
async def test_search_memories(mock_svc, mock_access_ok):
    mock_svc.search.return_value = [
        {"id": "mem-1", "content": "Behind on approvals.", "score": 0.91},
    ]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post(
            "/memories/search",
            json={"client_id": "client-1", "query": "approval delays", "top_k": 5},
            headers={"Authorization": "Bearer test-token"},
        )
    assert resp.status_code == 200
    assert resp.json()[0]["score"] == 0.91
