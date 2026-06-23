"""Unit tests for OrchestratorRunner."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from lib.orchestrator_runner import OrchestratorRunner


class _FakeGraph:
    def __init__(self, events):
        self._events = events

    async def astream_events(self, *_args, **_kwargs):
        for e in self._events:
            yield e


@pytest.mark.asyncio
async def test_orchestrator_runner_stream_emits_step_and_result() -> None:
    invoker = SimpleNamespace(invoke=AsyncMock(return_value="ok"))
    with patch("lib.orchestrator_runner._build_llm", return_value=object()), patch(
        "lib.orchestrator_runner.create_react_agent",
        return_value=_FakeGraph([]),
    ):
        runner = OrchestratorRunner(
            orchestrator_name="birthday_agent",
            system_prompt="Plan work",
            sub_agent_ids=["canva"],
            sub_agent_model_config={"canva": {"model_name": "gpt-4o-mini"}},
            invoker=invoker,
            model_config={"chat_model_provider": "openai", "model_name": "gpt-4o-mini"},
        )
    runner._graph = _FakeGraph(  # noqa: SLF001
        [
            {"event": "on_tool_start", "name": "invoke_canva"},
            {
                "event": "on_chain_end",
                "data": {"output": {"messages": [SimpleNamespace(content="Final output")]}},
            },
        ]
    )

    got = []
    async for event in runner.stream("create birthday post"):
        got.append(event)

    assert got[0]["type"] == "step"
    assert any(e.get("label", "").startswith("Running invoke_canva") for e in got if e["type"] == "step")
    assert got[-1] == {"type": "result", "data": "Final output"}
