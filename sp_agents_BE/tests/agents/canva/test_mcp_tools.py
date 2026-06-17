"""Tests for Canva MCP tool loading."""

from __future__ import annotations

import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from agents.canva.mcp_tools import (
    CANVA_MCP_URL,
    drop_canva_tools_cache,
    load_canva_mcp_tools,
    normalize_canva_access_token,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("abc123", "abc123"),
        ("Bearer tok", "tok"),
        ("bearer tok", "tok"),
        ('"quoted"', "quoted"),
        ("'quoted'", "quoted"),
        ("  Bearer  spaced  ", "spaced"),
    ],
)
def test_normalize_canva_access_token(raw: str, expected: str) -> None:
    assert normalize_canva_access_token(raw) == expected


@pytest.mark.asyncio
async def test_load_canva_mcp_tools_uses_streamable_http_and_bearer() -> None:
    drop_canva_tools_cache()
    mock_tools = [MagicMock(name="canva_tool")]
    fake_client_mod = MagicMock()
    MockClient = fake_client_mod.MultiServerMCPClient
    instance = MockClient.return_value
    instance.get_tools = AsyncMock(return_value=mock_tools)

    with patch.dict(
        "sys.modules",
        {
            "langchain_mcp_adapters": MagicMock(),
            "langchain_mcp_adapters.client": fake_client_mod,
        },
    ):
        tools = await load_canva_mcp_tools("Bearer test-token")

    assert tools == mock_tools
    MockClient.assert_called_once()
    call_kwargs = MockClient.call_args[0][0]
    assert "canva" in call_kwargs
    assert call_kwargs["canva"]["url"] == CANVA_MCP_URL
    assert call_kwargs["canva"]["transport"] == "streamable_http"
    assert call_kwargs["canva"]["headers"]["Authorization"] == "Bearer test-token"
    instance.get_tools.assert_awaited_once_with(server_name="canva")


@pytest.mark.asyncio
async def test_load_canva_mcp_tools_caches_by_token() -> None:
    drop_canva_tools_cache()
    mock_tools = [MagicMock(name="canva_tool")]
    fake_client_mod = MagicMock()
    MockClient = fake_client_mod.MultiServerMCPClient
    instance = MockClient.return_value
    instance.get_tools = AsyncMock(return_value=mock_tools)

    with patch.dict(
        "sys.modules",
        {
            "langchain_mcp_adapters": MagicMock(),
            "langchain_mcp_adapters.client": fake_client_mod,
        },
    ):
        first = await load_canva_mcp_tools("same-token")
        second = await load_canva_mcp_tools("same-token")

    assert first is second
    MockClient.assert_called_once()
