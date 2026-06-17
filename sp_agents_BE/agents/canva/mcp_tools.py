"""Load LangChain tools from Canva's official AI Connector Model Context Protocol (MCP) server."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from langchain_core.tools import BaseTool

logger = logging.getLogger(__name__)

# Streamable HTTP — https://www.canva.com/help/mcp-agent-setup/
CANVA_MCP_URL = "https://mcp.canva.com/mcp"

_tools_lock = asyncio.Lock()
_tools_cache: dict[str, list[BaseTool]] = {}


def normalize_canva_access_token(raw: str) -> str:
    """Strip accidental ``Bearer `` prefix from env or pasted header values."""
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    low = s.lower()
    if low.startswith("bearer "):
        return s[7:].strip()
    return s


async def load_canva_mcp_tools(access_token: str) -> list[BaseTool]:
    """Connect to Canva MCP and return LangChain tools.

    Auth header format: ``Authorization: Bearer <token>`` (OAuth access token).
    """
    try:
        from langchain_mcp_adapters.client import MultiServerMCPClient
    except ImportError as exc:
        raise RuntimeError(
            "Canva MCP requires langchain-mcp-adapters. Install with: pip install langchain-mcp-adapters"
        ) from exc

    token = normalize_canva_access_token(access_token)
    async with _tools_lock:
        cached = _tools_cache.get(token)
        if cached is not None:
            return cached

    headers: dict[str, Any] = {"Authorization": f"Bearer {token}"}

    client = MultiServerMCPClient(
        {
            "canva": {
                "url": CANVA_MCP_URL,
                "transport": "streamable_http",
                "headers": headers,
            },
        },
        tool_name_prefix=True,
    )
    tools = await client.get_tools(server_name="canva")
    logger.info("Canva MCP: loaded %d tools", len(tools))
    async with _tools_lock:
        _tools_cache[token] = tools
    return tools


def drop_canva_tools_cache() -> None:
    """Clear cached tool definitions (e.g. after token rotation)."""
    _tools_cache.clear()
