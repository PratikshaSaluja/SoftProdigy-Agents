"""Load LangChain tools from Semrush's hosted Model Context Protocol (MCP) server."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from langchain_core.tools import BaseTool

logger = logging.getLogger(__name__)

# Streamable HTTP only — https://developer.semrush.com/api/introduction/semrush-mcp/
SEMRUSH_MCP_URL = "https://mcp.semrush.com/v1/mcp"

_tools_lock = asyncio.Lock()
_tools_cache: dict[str, list[BaseTool]] = {}


def normalize_semrush_api_key(raw: str) -> str:
    """Strip accidental ``Apikey `` / ``Bearer `` prefixes from env or pasted header values."""
    s = raw.strip()
    low = s.lower()
    if low.startswith("apikey "):
        return s[7:].strip()
    if low.startswith("bearer "):
        return s[7:].strip()
    return s


async def load_semrush_mcp_tools(api_key: str) -> list[BaseTool]:
    """Connect to Semrush MCP and return LangChain tools.

    Auth header format: ``Authorization: Apikey <key>`` (see Semrush MCP docs).
    """
    try:
        from langchain_mcp_adapters.client import MultiServerMCPClient
    except ImportError as exc:
        raise RuntimeError(
            "Semrush MCP requires langchain-mcp-adapters. Install with: pip install langchain-mcp-adapters"
        ) from exc

    key = normalize_semrush_api_key(api_key)
    async with _tools_lock:
        cached = _tools_cache.get(key)
        if cached is not None:
            return cached

    headers: dict[str, Any] = {"Authorization": f"Apikey {key}"}

    client = MultiServerMCPClient(
        {
            "semrush": {
                "url": SEMRUSH_MCP_URL,
                "transport": "streamable_http",
                "headers": headers,
            },
        },
        tool_name_prefix=True,
    )
    tools = await client.get_tools(server_name="semrush")
    logger.info("Semrush MCP: loaded %d tools", len(tools))
    async with _tools_lock:
        _tools_cache[key] = tools
    return tools


def drop_semrush_tools_cache() -> None:
    _tools_cache.clear()
