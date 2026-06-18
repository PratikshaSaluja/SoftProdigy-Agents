"""
AgentRunner — generic LangGraph ReAct agent runner.
Reusable base for all SP Agents agents. No domain knowledge here.
"""
import json
import logging
import os
import re
from collections.abc import AsyncIterator
from typing import Any

logger = logging.getLogger(__name__)

from dotenv import load_dotenv
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool

load_dotenv()

# Disable OpenAI's 120s streaming chunk timeout. Tools like processing Excel can take long.
os.environ["LANGCHAIN_OPENAI_STREAM_CHUNK_TIMEOUT_S"] = "0"

DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "claude-opus-4-6")


def _friendly_stream_error(exc: BaseException) -> str:
    """Turn provider exceptions into short messages for the chat UI (logs still get the full traceback)."""
    raw = str(exc)
    lower = raw.lower()
    if "credit balance is too low" in lower or "too low to access the anthropic api" in lower:
        return (
            "Anthropic refused this request: your API credit balance is too low. "
            "Add credits under Plans & Billing in the Anthropic console, or change this agent’s "
            "Firestore `config` to use `chat_model_provider: \"openai\"` (and set OPENAI_API_KEY)."
        )
    return raw


def _build_llm(
    model_config: dict | None,
    *,
    max_tokens: int = 4096,
) -> BaseChatModel:
    """Build chat LLM from Firestore `config` (chat_model_provider + model_name)."""
    cfg = model_config or {}
    provider = (cfg.get("chat_model_provider") or "claude").lower()
    model_name = (cfg.get("model_name") or "").strip() or DEFAULT_MODEL

    if provider in ("openai", "chatgpt"):
        try:
            from langchain_openai import ChatOpenAI
        except ImportError as exc:
            raise RuntimeError(
                "langchain-openai is required for OpenAI models. Install langchain-openai."
            ) from exc
        return ChatOpenAI(
            model=model_name,
            max_tokens=max_tokens,
            api_key=os.getenv("OPENAI_API_KEY"),
        )

    # claude / anthropic (default)
    from langchain_anthropic import ChatAnthropic

    return ChatAnthropic(
        model=model_name,
        max_tokens=max_tokens,
        api_key=os.getenv("ANTHROPIC_API_KEY"),
    )


class AgentRunner:
    def __init__(
        self,
        agent_name: str,
        system_prompt: str,
        tools: list[BaseTool],
        model_config: dict | None = None,
        max_tokens: int = 4096,
    ):
        self.agent_name = agent_name
        llm = _build_llm(model_config, max_tokens=max_tokens)
        from langgraph.prebuilt import create_react_agent

        self.graph = create_react_agent(model=llm, tools=tools, prompt=system_prompt)

    async def stream(
        self,
        user_message: str,
        client_id: str = "default",
        history: list[dict] | None = None,
    ) -> AsyncIterator[dict]:
        """
        Async generator that yields dicts:
          {"type": "step",   "label": str}
          {"type": "result", "data": dict | str}
          {"type": "error",  "message": str}
        Caller is responsible for emitting "done".
        """
        config = self._make_config(self.agent_name, client_id)
        messages = list(history) if history else []
        messages.append({"role": "user", "content": user_message})

        result_emitted = False
        last_text: str | None = None  # fallback: last non-empty text from any chain end

        try:
            async for event in self.graph.astream_events(
                {"messages": messages},
                config=config,
                version="v2",
            ):
                kind = event.get("event")
                if kind == "on_tool_start":
                    tool_name = event.get("name", "")
                    logger.debug("[%s] tool_start: %s", self.agent_name, tool_name)
                    yield {"type": "step", "label": self._tool_label(tool_name)}
                elif kind == "on_tool_end":
                    logger.debug("[%s] tool_end: %s", self.agent_name, event.get("name"))
                elif kind == "on_chain_end":
                    data = event.get("data")
                    if not isinstance(data, dict):
                        continue
                    chain_messages = AgentRunner._messages_from_chain_output(data.get("output"))
                    if chain_messages:
                        text = self._extract_last_text(chain_messages)
                        if text:
                            last_text = text  # always track the latest candidate
                            try:
                                parsed = self._parse_json(text)
                                logger.debug("[%s] result (JSON) emitted", self.agent_name)
                                yield {"type": "result", "data": parsed}
                                result_emitted = True
                            except ValueError:
                                # Not valid JSON — could be an intermediate chain end;
                                # we'll emit as plain text at the end if nothing better arrives.
                                logger.debug(
                                    "[%s] chain_end non-JSON (len=%d): %s…",
                                    self.agent_name, len(text), text[:120],
                                )
        except Exception as exc:
            logger.exception("[%s] stream error: %s", self.agent_name, exc)
            yield {"type": "error", "message": _friendly_stream_error(exc)}
            return

        # If the agent never produced parseable JSON, emit the last text we saw
        # (e.g. a conversational reply or an error explanation from the LLM).
        if not result_emitted and last_text:
            logger.debug("[%s] fallback plain-text result (len=%d)", self.agent_name, len(last_text))
            yield {"type": "result", "data": last_text}

    async def run(self, user_message: str, client_id: str = "default") -> Any:
        config = self._make_config(self.agent_name, client_id)
        result = await self.graph.ainvoke(
            {"messages": [{"role": "user", "content": user_message}]},
            config=config,
        )
        text = self._extract_last_text(result["messages"])
        return self._parse_json(text)

    @staticmethod
    def _messages_from_chain_output(output: Any) -> list:
        """
        LangGraph astream_events v2 sometimes puts messages in output['messages'],
        and sometimes output is the message list directly.
        """
        if output is None:
            return []
        if isinstance(output, dict):
            msgs = output.get("messages")
            return msgs if isinstance(msgs, list) else []
        if isinstance(output, list):
            return output
        return []

    @staticmethod
    def _tool_label(tool_name: str) -> str:
        labels = {
            "get_keyword_overview": "Fetching keyword data from SEMrush...",
            "get_related_keywords": "Expanding keyword cluster...",
            "create_asana_task": "Creating Asana task...",
            "list_clients": "Loading clients...",
            "get_client": "Loading client details...",
            "create_client": "Creating client...",
            "update_client": "Updating client...",
            "delete_client": "Deleting client...",
            "query_memories": "Searching memories and generating answer...",
            "search_documents": "Searching Google Drive for documents...",
            "list_recent_documents": "Listing recent Google Docs...",
            "get_document": "Reading Google Doc content...",
        }
        return labels.get(tool_name, f"Running {tool_name}...")

    @staticmethod
    def _make_config(agent_name: str, client_id: str) -> RunnableConfig:
        # No thread_id — each ainvoke starts a fresh stateless graph.
        # If you add thread_id for memory, be aware that concurrent
        # requests with the same thread_id will share state.
        return RunnableConfig(
            run_name=agent_name,
            tags=[agent_name, f"client:{client_id}"],
            metadata={"agent": agent_name, "client_id": client_id},
            recursion_limit=150,
        )

    @staticmethod
    def _extract_last_text(messages: list) -> str:
        for msg in reversed(messages):
            if isinstance(msg, AIMessage):
                content = msg.content
                if isinstance(content, list):
                    return "\n".join(
                        b["text"]
                        for b in content
                        if isinstance(b, dict) and b.get("type") == "text"
                    )
                return str(content)
        return ""

    @staticmethod
    def _parse_json(text: str) -> Any:
        text = text.strip()
        # Extract fenced JSON block from anywhere in the text
        fence_match = re.search(r"```(?:json)?\n([\s\S]*?)```", text)
        if fence_match:
            text = fence_match.group(1).strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Agent did not return valid JSON: {exc}\n\nRaw output:\n{text}"
            ) from exc
