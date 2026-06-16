"""Route tests for /clients — ClientRepo is mocked."""
import pytest
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient, ASGITransport
from api.main import app


@pytest.fixture
def mock_repo():
    with patch("api.routes.clients.ClientRepo") as MockRepo:
        instance = AsyncMock()
        MockRepo.return_value = instance
        yield instance


@pytest.mark.asyncio
async def test_create_client(mock_repo):
    mock_repo.create.return_value = {
        "id": "client-1", "name": "Goldwater Thompson",
        "slug": "goldwater-thompson", "status": "active",
        "authorized_users": ["user-1"], "integrations": {},
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post(
            "/clients",
            json={"name": "Goldwater Thompson", "slug": "goldwater-thompson"},
            headers={"Authorization": "Bearer test-token"},
        )
    assert resp.status_code == 201
    assert resp.json()["name"] == "Goldwater Thompson"


@pytest.mark.asyncio
async def test_list_clients(mock_repo):
    mock_repo.list_for_user.return_value = {
        "items": [
            {"id": "client-1", "name": "Goldwater Thompson", "slug": "goldwater-thompson",
             "status": "active", "integrations": {}},
        ],
        "next_cursor": None,
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/clients", headers={"Authorization": "Bearer test-token"})
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) == 1
    assert body["next_cursor"] is None


@pytest.mark.asyncio
async def test_get_client_not_found(mock_repo):
    mock_repo.get.return_value = None
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/clients/missing", headers={"Authorization": "Bearer test-token"})
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_delete_client(mock_repo):
    mock_repo.delete.return_value = True
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.delete(
            "/clients/client-1",
            headers={"Authorization": "Bearer test-token"},
        )
    assert resp.status_code == 204
    mock_repo.delete.assert_awaited_once_with("client-1", "user-1")


@pytest.mark.asyncio
async def test_update_client(mock_repo):
    mock_repo.update.return_value = {
        "id": "client-1", "name": "Updated Name", "slug": "goldwater-thompson",
        "status": "at-risk", "integrations": {},
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.patch(
            "/clients/client-1",
            json={"status": "at-risk"},
            headers={"Authorization": "Bearer test-token"},
        )
    assert resp.status_code == 200
    assert resp.json()["status"] == "at-risk"
