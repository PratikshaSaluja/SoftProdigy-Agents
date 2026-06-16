"""Load LangChain tools from HighLevel's hosted Model Context Protocol (MCP) server."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from langchain_core.tools import BaseTool

logger = logging.getLogger(__name__)

GHL_MCP_URL = "https://services.leadconnectorhq.com/mcp/"

_tools_lock = asyncio.Lock()
_tools_cache: dict[str, list[BaseTool]] = {}
"""Key: normalized pit + '|' + (location_id or '') — tool definitions are reused across requests."""


def normalize_ghl_pit(raw: str) -> str:
    s = raw.strip()
    if s.lower().startswith("bearer "):
        s = s[7:].strip()
    return s


def _cache_key(pit: str, location_id: str | None) -> str:
    lid = (location_id or "").strip()
    return f"{normalize_ghl_pit(pit)}|{lid}"


async def load_ghl_mcp_tools(pit: str, location_id: str | None = None) -> list[BaseTool]:
    """Connect to the HighLevel MCP endpoint and return LangChain tools (streamable HTTP transport).

    See https://marketplace.gohighlevel.com/docs/other/mcp/
    """
    try:
        from langchain_mcp_adapters.client import MultiServerMCPClient
    except ImportError as exc:
        raise RuntimeError(
            "HighLevel MCP requires langchain-mcp-adapters. Install with: pip install langchain-mcp-adapters"
        ) from exc

    token = normalize_ghl_pit(pit)
    key = _cache_key(token, location_id)
    async with _tools_lock:
        cached = _tools_cache.get(key)
        if cached is not None:
            return cached

    headers: dict[str, Any] = {"Authorization": f"Bearer {token}"}
    lid = (location_id or "").strip()
    if lid:
        headers["locationId"] = lid

    client = MultiServerMCPClient(
        {
            "ghl": {
                "url": GHL_MCP_URL,
                "transport": "streamable_http",
                "headers": headers,
            },
        },
        tool_name_prefix=True,
    )
    tools = await client.get_tools(server_name="ghl")
    logger.info("HighLevel MCP: loaded %d tools for locationId=%r", len(tools), lid or None)
    async with _tools_lock:
        _tools_cache[key] = tools
    return tools


def drop_ghl_tools_cache() -> None:
    """Clear cached tool definitions (e.g. after token rotation)."""
    _tools_cache.clear()
