"""Unit tests for WorkflowRunner."""
from unittest.mock import AsyncMock

import pytest

from lib.workflow_runner import WorkflowRunner


def _definition() -> dict:
    return {
        "nodes": [
            {"id": "input-1", "type": "input", "label": "Start", "position": {"x": 0, "y": 0}},
            {
                "id": "node-a",
                "type": "sub_agent",
                "sub_agent_id": "canva",
                "role": "Step A",
                "position": {"x": 100, "y": 0},
            },
            {
                "id": "node-b",
                "type": "sub_agent",
                "sub_agent_id": "microsoft",
                "role": "Step B",
                "position": {"x": 200, "y": 0},
            },
        ],
        "edges": [
            {"id": "e1", "source": "input-1", "target": "node-a"},
            {"id": "e2", "source": "node-a", "target": "node-b"},
        ],
    }


@pytest.mark.asyncio
async def test_runner_single_node_only() -> None:
    invoker = AsyncMock()
    invoker.invoke = AsyncMock(return_value="only-b")

    runner = WorkflowRunner(
        workflow_name="Test",
        definition=_definition(),
        invoker=invoker,
        sub_agent_model_config={},
    )

    events: list[dict] = []
    async for event in runner.stream("direct input", target_node_id="node-b"):
        events.append(event)

    assert invoker.invoke.await_count == 1
    task = invoker.invoke.await_args_list[0].kwargs["task"]
    assert "direct input" in task
    assert "output-a" not in task
    assert events[0]["type"] == "node_start"
    assert events[0]["node_id"] == "node-b"
    assert events[-1]["type"] == "done"
    assert events[-1]["output"] == "only-b"


@pytest.mark.asyncio
async def test_runner_chains_outputs_between_nodes() -> None:
    invoker = AsyncMock()
    invoker.invoke = AsyncMock(side_effect=["output-a", "output-b"])

    runner = WorkflowRunner(
        workflow_name="Test",
        definition=_definition(),
        invoker=invoker,
        sub_agent_model_config={},
    )

    events: list[dict] = []
    async for event in runner.stream("hello"):
        events.append(event)

    assert invoker.invoke.await_count == 2
    first_task = invoker.invoke.await_args_list[0].kwargs["task"]
    second_task = invoker.invoke.await_args_list[1].kwargs["task"]
    assert "hello" in first_task
    assert "output-a" in second_task
    assert events[-1]["type"] == "done"
    assert events[-1]["output"] == "output-b"


@pytest.mark.asyncio
async def test_runner_stops_before_next_node_when_should_stop() -> None:
    invoker = AsyncMock()
    invoker.invoke = AsyncMock(return_value="output-a")

    stop_after_first = False

    async def should_stop() -> bool:
        return stop_after_first

    runner = WorkflowRunner(
        workflow_name="Test",
        definition=_definition(),
        invoker=invoker,
        sub_agent_model_config={},
    )

    events: list[dict] = []
    async for event in runner.stream("hello", should_stop=should_stop):
        events.append(event)
        if event.get("type") == "node_complete":
            stop_after_first = True

    assert invoker.invoke.await_count == 1
    assert events[-1]["type"] == "cancelled"
    assert events[-1]["node_id"] == "node-b"
    assert events[-1]["scope"] == "workflow"
