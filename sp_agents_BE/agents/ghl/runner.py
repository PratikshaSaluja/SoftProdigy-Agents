"""Lazy LangGraph runner: builds ReAct agent after HighLevel MCP tools are fetched (async)."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from langgraph.prebuilt import create_react_agent

from agents.ghl.agent import AGENT_NAME, SYSTEM_PROMPT
from agents.ghl.mcp_tools import load_ghl_mcp_tools, normalize_ghl_pit
from lib.runner import AgentRunner, _build_llm, _friendly_stream_error  # noqa: SLF001

logger = logging.getLogger(__name__)

_graph_lock = asyncio.Lock()
_graph_cache: dict[str, Any] = {}


def _graph_cache_key(model_config: dict | None, pit: str, location_id: str | None) -> str:
    return json.dumps(
        {
            "pit": normalize_ghl_pit(pit),
            "lid": (location_id or "").strip(),
            "mc": model_config or {},
        },
        sort_keys=True,
    )


class GHLMCPAgentRunner:
    """Same streaming contract as ``AgentRunner``, but MCP tools load on first ``stream`` (async I/O)."""

    def __init__(
        self,
        *,
        pit: str,
        location_id: str | None,
        model_config: dict | None = None,
    ):
        self.agent_name = AGENT_NAME
        self._pit = pit
        self._location_id = location_id
        self._model_config = model_config
        self._graph = None

    async def _ensure_graph(self) -> Any:
        key = _graph_cache_key(self._model_config, self._pit, self._location_id)
        async with _graph_lock:
            g = _graph_cache.get(key)
            if g is not None:
                self._graph = g
                return g

        tools = await load_ghl_mcp_tools(self._pit, self._location_id)
        llm = _build_llm(self._model_config)
        graph = create_react_agent(model=llm, tools=tools, prompt=SYSTEM_PROMPT)
        async with _graph_lock:
            _graph_cache[key] = graph
        self._graph = graph
        return graph

    async def stream(
        self,
        user_message: str,
        client_id: str = "default",
        history: list[dict] | None = None,
    ) -> AsyncIterator[dict]:
        lid = (self._location_id or "").strip()
        ctx = (
            f"[HighLevel context: default locationId is `{lid}` — use it for location-scoped tools when applicable.]\n\n"
            if lid
            else "[HighLevel context: no default locationId — ask the user or pass locationId in tool args if required.]\n\n"
        )
        augmented = ctx + (user_message or "")

        config = AgentRunner._make_config(self.agent_name, client_id)  # noqa: SLF001
        messages = list(history) if history else []
        messages.append({"role": "user", "content": augmented})

        result_emitted = False
        last_text: str | None = None

        try:
            graph = await self._ensure_graph()
            async for event in graph.astream_events(
                {"messages": messages},
                config=config,
                version="v2",
            ):
                kind = event.get("event")
                if kind == "on_tool_start":
                    tool_name = event.get("name", "")
                    logger.debug("[%s] tool_start: %s", self.agent_name, tool_name)
                    yield {"type": "step", "label": AgentRunner._tool_label(tool_name)}  # noqa: SLF001
                elif kind == "on_tool_end":
                    logger.debug("[%s] tool_end: %s", self.agent_name, event.get("name"))
                elif kind == "on_chain_end":
                    data = event.get("data")
                    if not isinstance(data, dict):
                        continue
                    chain_messages = AgentRunner._messages_from_chain_output(data.get("output"))  # noqa: SLF001
                    if chain_messages:
                        text = AgentRunner._extract_last_text(chain_messages)  # noqa: SLF001
                        if text:
                            last_text = text
                            try:
                                parsed = AgentRunner._parse_json(text)  # noqa: SLF001
                                logger.debug("[%s] result (JSON) emitted", self.agent_name)
                                yield {"type": "result", "data": parsed}
                                result_emitted = True
                            except ValueError:
                                logger.debug(
                                    "[%s] chain_end non-JSON (len=%d): %s…",
                                    self.agent_name,
                                    len(text),
                                    text[:120],
                                )
        except Exception as exc:
            logger.exception("[%s] stream error: %s", self.agent_name, exc)
            yield {"type": "error", "message": _friendly_stream_error(exc)}
            return

        if not result_emitted and last_text:
            logger.debug("[%s] fallback plain-text result (len=%d)", self.agent_name, len(last_text))
            yield {"type": "result", "data": last_text}
