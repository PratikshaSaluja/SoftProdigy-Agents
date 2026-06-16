"""Tests for Operations Brain agent factory."""
from unittest.mock import patch

from agents.operations_brain.agent import AGENT_NAME, SYSTEM_PROMPT, build_runner
from agents.operations_brain.tools import CaptureSession


def test_build_runner_returns_agent_runner():
    session = CaptureSession(client_id="client-1")

    with patch("agents.operations_brain.agent.AgentRunner") as MockRunner:
        MockRunner.return_value = object()
        result = build_runner(session)

    MockRunner.assert_called_once()
    call_kwargs = MockRunner.call_args.kwargs
    assert call_kwargs["agent_name"] == "operations_brain"
    assert len(call_kwargs["tools"]) == 3


def test_system_prompt_contains_key_instructions():
    assert "search_memories" in SYSTEM_PROMPT
    assert "write_memory" in SYSTEM_PROMPT
    assert "propose_action" in SYSTEM_PROMPT
    assert "JSON" in SYSTEM_PROMPT


def test_agent_name_constant():
    assert AGENT_NAME == "operations_brain"
