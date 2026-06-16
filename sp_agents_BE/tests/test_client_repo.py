"""Unit tests for ClientRepo — Postgres session is mocked."""
import pytest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from lib.client_models import ClientCreate
from lib.client_repo import ClientRepo
from lib.models import Client


@pytest.fixture
def mock_session():
    session = AsyncMock()
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=session)
    cm.__aexit__ = AsyncMock(return_value=None)
    with patch("lib.client_repo.async_session_maker", return_value=cm):
        yield session


@pytest.mark.asyncio
async def test_create_client(mock_session):
    with patch("lib.client_repo.create_text_channel_for_slug", AsyncMock(return_value=None)):
        async def refresh(row):
            row.id = "client-1"

        mock_session.refresh = AsyncMock(side_effect=refresh)
        repo = ClientRepo()
        payload = ClientCreate(name="Goldwater Thompson", slug="goldwater-thompson")
        result = await repo.create(payload, user_id="user-1")

        assert result["name"] == "Goldwater Thompson"
        assert result["slug"] == "goldwater-thompson"
        assert result["status"] == "active"
        assert "user-1" in result["authorized_users"]


@pytest.mark.asyncio
async def test_get_client_denies_unauthorized_user(mock_session):
    now = datetime.now(timezone.utc)
    row = Client(
        id="client-1",
        name="X",
        slug="x",
        status="active",
        authorized_users=["other-user"],
        integrations={},
        created_at=now,
    )
    mock_session.get = AsyncMock(return_value=row)
    repo = ClientRepo()
    result = await repo.get("client-1", "user-1")
    assert result is None
