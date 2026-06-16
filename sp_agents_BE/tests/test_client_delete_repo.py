"""ClientRepo.delete — Postgres session is mocked."""
import pytest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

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
async def test_delete_client_success(mock_session):
    now = datetime.now(timezone.utc)
    row = Client(
        id="client-1",
        name="Test",
        slug="test",
        status="active",
        authorized_users=["user-1"],
        integrations={},
        created_at=now,
    )

    async def get_side_effect(model, pk):
        if pk == "client-1":
            return row
        return None

    mock_session.get = AsyncMock(side_effect=get_side_effect)

    with patch("lib.client_repo.delete_text_channel", AsyncMock()):
        repo = ClientRepo()
        ok = await repo.delete("client-1", "user-1")

    assert ok is True
    mock_session.commit.assert_awaited()


@pytest.mark.asyncio
async def test_delete_client_denied(mock_session):
    mock_session.get = AsyncMock(return_value=None)
    repo = ClientRepo()
    ok = await repo.delete("client-1", "user-1")
    assert ok is False
