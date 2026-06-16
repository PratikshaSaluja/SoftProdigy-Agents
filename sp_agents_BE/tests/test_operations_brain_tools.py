"""Tests for Operations Brain tools — MemoryService is mocked."""
import pytest
from unittest.mock import AsyncMock, patch
from agents.operations_brain.tools import CaptureSession, make_tools


@pytest.fixture
def session():
    return CaptureSession(client_id="client-1")


@pytest.mark.asyncio
async def test_search_memories_tool_returns_formatted_results(session):
    mock_results = [
        {"type": "insight", "content": "Client focuses on SEO", "score": 0.92},
        {"type": "decision", "content": "Increase ad spend Q2", "score": 0.85},
    ]
    with patch("agents.operations_brain.tools.MemoryService") as MockSvc:
        MockSvc.return_value.search = AsyncMock(return_value=mock_results)
        tools = make_tools(session)
        search_tool = next(t for t in tools if t.name == "search_memories")
        result = await search_tool.ainvoke({"query": "SEO strategy", "top_k": 5})

    assert "[insight]" in result
    assert "Client focuses on SEO" in result
    assert "0.92" in result


@pytest.mark.asyncio
async def test_search_memories_tool_no_results(session):
    with patch("agents.operations_brain.tools.MemoryService") as MockSvc:
        MockSvc.return_value.search = AsyncMock(return_value=[])
        tools = make_tools(session)
        search_tool = next(t for t in tools if t.name == "search_memories")
        result = await search_tool.ainvoke({"query": "anything"})

    assert result == "No relevant memories found."


@pytest.mark.asyncio
async def test_write_memory_tool_increments_counter(session):
    with patch("agents.operations_brain.tools.MemoryService") as MockSvc:
        MockSvc.return_value.write = AsyncMock(return_value={"id": "mem-1"})
        tools = make_tools(session)
        write_tool = next(t for t in tools if t.name == "write_memory")
        await write_tool.ainvoke({
            "memory_type": "insight",
            "content": "Client is growing fast",
            "tags": "growth, q2",
        })

    assert session.memories_written == 1


@pytest.mark.asyncio
async def test_write_memory_tool_passes_correct_payload(session):
    captured = {}

    async def fake_write(payload):
        captured["payload"] = payload
        return {"id": "mem-1"}

    with patch("agents.operations_brain.tools.MemoryService") as MockSvc:
        MockSvc.return_value.write = fake_write
        tools = make_tools(session)
        write_tool = next(t for t in tools if t.name == "write_memory")
        await write_tool.ainvoke({
            "memory_type": "decision",
            "content": "Pause Google Ads",
            "tags": "ads, pause",
        })

    payload = captured["payload"]
    assert payload.client_id == "client-1"
    assert payload.type == "decision"
    assert payload.content == "Pause Google Ads"
    assert payload.agent_id == "operations_brain"
    assert payload.source == "agent_run"
    assert "ads" in payload.tags
    assert "pause" in payload.tags


def test_propose_action_tool_appends_to_session(session):
    tools = make_tools(session)
    propose_tool = next(t for t in tools if t.name == "propose_action")
    propose_tool.invoke({
        "action_type": "create_task",
        "description": "Update Asana board",
        "priority": "high",
    })

    assert len(session.proposed_actions) == 1
    assert session.proposed_actions[0].action_type == "create_task"
    assert session.proposed_actions[0].priority == "high"


def test_make_tools_returns_three_tools(session):
    tools = make_tools(session)
    names = {t.name for t in tools}
    assert names == {"search_memories", "write_memory", "propose_action"}
