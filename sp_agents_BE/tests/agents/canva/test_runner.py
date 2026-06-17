"""Tests for Canva MCP agent runner."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from agents.canva.runner import CanvaMCPAgentRunner


def test_augment_user_message_includes_brand_kit() -> None:
    runner = CanvaMCPAgentRunner(access_token="tok", brand_kit_id="kit-42")
    augmented = runner._augment_user_message("List my designs")
    assert "brand_kit_id is `kit-42`" in augmented
    assert augmented.endswith("List my designs")


def test_augment_user_message_without_brand_kit() -> None:
    runner = CanvaMCPAgentRunner(access_token="tok")
    assert runner._augment_user_message("List my designs") == "List my designs"


@pytest.mark.asyncio
async def test_stream_yields_step_and_result() -> None:
    runner = CanvaMCPAgentRunner(access_token="tok", brand_kit_id="kit-1")
    mock_graph = MagicMock()

    async def fake_astream_events(*_args, **_kwargs):
        yield {"event": "on_tool_start", "name": "canva_list_designs"}
        yield {
            "event": "on_chain_end",
            "data": {"output": {"messages": [MagicMock(content="Done")]}}
        }

    mock_graph.astream_events = fake_astream_events

    with patch.object(runner, "_ensure_graph", AsyncMock(return_value=mock_graph)):
        with patch(
            "agents.canva.runner.AgentRunner._messages_from_chain_output",
            return_value=[MagicMock(content="Done")],
        ):
            with patch(
                "agents.canva.runner.AgentRunner._extract_last_text",
                return_value="Done",
            ):
                events = [event async for event in runner.stream("hello")]

    types = [e["type"] for e in events]
    assert "step" in types
    assert "result" in types
