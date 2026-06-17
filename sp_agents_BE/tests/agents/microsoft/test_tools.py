"""Tests for Microsoft Teams tools."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from agents.microsoft.tools import make_tools


def _fake_client(get_payload=None, post_payload=None):
    client = AsyncMock()
    get_resp = MagicMock()
    get_resp.raise_for_status = MagicMock()
    get_resp.json = MagicMock(return_value=get_payload or {"value": []})
    post_resp = MagicMock()
    post_resp.raise_for_status = MagicMock()
    post_resp.json = MagicMock(return_value=post_payload or {"id": "msg-1"})
    client.get = AsyncMock(return_value=get_resp)
    client.post = AsyncMock(return_value=post_resp)
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=client)
    cm.__aexit__ = AsyncMock(return_value=None)
    return cm


def _tool_by_name(tools, name: str):
    for t in tools:
        if t.name == name:
            return t
    raise AssertionError(f"tool {name} not found")


@pytest.mark.asyncio
async def test_list_teams_returns_lines() -> None:
    tools = make_tools("token")
    t = _tool_by_name(tools, "list_teams")
    with patch("agents.microsoft.tools.httpx.AsyncClient", return_value=_fake_client(get_payload={"value": [{"id": "t1", "displayName": "Marketing"}]})):
        out = await t.ainvoke({})
    assert "Marketing" in out
    assert "team_id: t1" in out


@pytest.mark.asyncio
async def test_post_channel_message_success() -> None:
    tools = make_tools("token")
    t = _tool_by_name(tools, "post_channel_message")
    with patch("agents.microsoft.tools.httpx.AsyncClient", return_value=_fake_client()):
        out = await t.ainvoke(
            {"team_id": "team-1", "channel_id": "chan-1", "content": "hello", "image_url": "https://img"}
        )
    assert "Message posted successfully" in out
