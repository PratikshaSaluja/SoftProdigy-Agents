"""Unit tests for ChatRepo — Postgres session is mocked."""
import pytest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from lib.chat_repo import ChatRepo
from lib.models import Conversation


@pytest.fixture
def mock_session():
    session = AsyncMock()
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=session)
    cm.__aexit__ = AsyncMock(return_value=None)
    with patch("lib.chat_repo.async_session_maker", return_value=cm):
        yield session


@pytest.mark.asyncio
async def test_create_conversation(mock_session):
    repo = ChatRepo()

    async def refresh(row):
        row.id = "conv-1"

    mock_session.refresh = AsyncMock(side_effect=refresh)

    result = await repo.create_conversation("user-1", "Test title")

    assert result["user_id"] == "user-1"
    assert result["title"] == "Test title"
    mock_session.add.assert_called_once()
    mock_session.commit.assert_awaited()


@pytest.mark.asyncio
async def test_get_conversation_not_found(mock_session):
    mock_session.get = AsyncMock(return_value=None)
    repo = ChatRepo()
    result = await repo.get_conversation("missing", "user-1")
    assert result is None


@pytest.mark.asyncio
async def test_get_conversation_wrong_user(mock_session):
    now = datetime.now(timezone.utc)
    row = Conversation(
        id="conv-1",
        user_id="other-user",
        title="Hi",
        agent_id=None,
        created_at=now,
        updated_at=now,
    )
    mock_session.get = AsyncMock(return_value=row)
    repo = ChatRepo()
    result = await repo.get_conversation("conv-1", "user-1")
    assert result is None
