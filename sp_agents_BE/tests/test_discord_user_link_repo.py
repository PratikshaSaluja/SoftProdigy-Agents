"""Unit tests for DiscordUserLinkRepo — Postgres session is mocked."""
import pytest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from lib.discord_user_link_repo import DiscordUserLinkRepo
from lib.models import DiscordUserLink


@pytest.fixture
def mock_session():
    session = AsyncMock()
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=session)
    cm.__aexit__ = AsyncMock(return_value=None)
    with patch("lib.discord_user_link_repo.async_session_maker", return_value=cm):
        yield session


@pytest.mark.asyncio
async def test_get_firebase_uid_returns_none_when_missing(mock_session):
    mock_session.get = AsyncMock(return_value=None)
    out = await DiscordUserLinkRepo().get_firebase_uid_for_discord("123")
    assert out is None


@pytest.mark.asyncio
async def test_get_firebase_uid_returns_value(mock_session):
    row = DiscordUserLink(
        discord_user_id="123",
        user_id="keycloak-abc",
        updated_at=datetime.now(timezone.utc),
    )
    mock_session.get = AsyncMock(return_value=row)
    out = await DiscordUserLinkRepo().get_firebase_uid_for_discord("123")
    assert out == "keycloak-abc"


@pytest.mark.asyncio
async def test_upsert_creates_row(mock_session):
    mock_session.get = AsyncMock(return_value=None)
    await DiscordUserLinkRepo().upsert("987654321", "keycloak-xyz")
    mock_session.add.assert_called_once()
    mock_session.commit.assert_awaited()
