"""Orchestrator runner that lets a parent agent call sub-agents as tools."""
from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Any

from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from langgraph.prebuilt import create_react_agent

from lib.runner import _build_llm, _friendly_stream_error  # noqa: SLF001
from lib.sub_agent_invoker import SubAgentInvoker

logger = logging.getLogger(__name__)


class OrchestratorRunner:
    def __init__(
        self,
        *,
        orchestrator_name: str,
        system_prompt: str,
        sub_agent_ids: list[str],
        sub_agent_model_config: dict[str, dict],
        invoker: SubAgentInvoker,
        model_config: dict | None = None,
        max_tokens: int = 4096,
    ) -> None:
        self.agent_name = orchestrator_name
        self._invoker = invoker
        self._sub_agent_model_config = sub_agent_model_config
        self._sub_agent_ids = list(dict.fromkeys(sub_agent_ids))
        llm = _build_llm(model_config, max_tokens=max_tokens)
        self._graph = create_react_agent(
            model=llm,
            tools=self._build_tools(),
            prompt=self._build_system_prompt(system_prompt),
        )

    def _build_system_prompt(self, custom_prompt: str) -> str:
        allowed = ", ".join(self._sub_agent_ids)
        return (
            f"{custom_prompt.strip()}\n\n"
            "You are an orchestration agent. Decide which sub-agent(s) to call and in what order. "
            "Use only the provided tool functions. You may call multiple sub-agents sequentially and then "
            "produce a concise final answer for the user.\n"
            f"Allowed sub-agents: {allowed}"
        )

    def _build_tools(self) -> list:
        tools: list = []
        for sub_agent_id in self._sub_agent_ids:
            tools.append(self._make_sub_agent_tool(sub_agent_id))
        return tools

    def _make_sub_agent_tool(self, sub_agent_id: str):
        @tool(f"invoke_{sub_agent_id}")
        async def invoke_sub_agent(task: str) -> str:
            """Invoke one sub-agent to execute a delegated task."""
            logger.info("orchestrator invoking sub-agent=%s", sub_agent_id)
            return await self._invoker.invoke(
                sub_agent_id,
                task=task,
                history=None,
                model_config=self._sub_agent_model_config.get(sub_agent_id) or {},
            )

        return invoke_sub_agent

    async def stream(
        self,
        user_message: str,
        client_id: str = "default",
        history: list[dict] | None = None,
    ) -> AsyncIterator[dict]:
        del client_id
        messages: list[Any] = []
        if history:
            for msg in history:
                role = str(msg.get("role") or "user")
                content = str(msg.get("content") or "")
                messages.append({"role": role, "content": content})
        messages.append(HumanMessage(content=user_message))
        final_text: str | None = None
        try:
            yield {"type": "step", "label": "Planning next sub-agent actions..."}
            async for event in self._graph.astream_events({"messages": messages}, version="v2"):
                kind = event.get("event")
                if kind == "on_tool_start":
                    yield {"type": "step", "label": f"Running {event.get('name', 'sub-agent')}"}
                elif kind == "on_chain_end":
                    data = event.get("data") or {}
                    output = data.get("output")
                    if isinstance(output, dict):
                        msgs = output.get("messages")
                        if isinstance(msgs, list) and msgs:
                            last = msgs[-1]
                            if hasattr(last, "content"):
                                text = str(last.content).strip()
                                if text:
                                    final_text = text
            if final_text is None:
                final_text = "Done."
            yield {"type": "result", "data": final_text}
        except Exception as exc:
            msg = _friendly_stream_error(exc)
            yield {"type": "error", "message": msg}
