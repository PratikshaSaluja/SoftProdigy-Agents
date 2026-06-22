"""Tests for Canva agent registry wiring."""

from __future__ import annotations

from unittest.mock import patch

from agents.registry import get_runner


def test_get_runner_canva_returns_none_without_token() -> None:
    assert get_runner("canva", canva_access_token=None) is None
    assert get_runner("canva", canva_access_token="") is None


def test_get_runner_canva_returns_runner_with_token() -> None:
    with patch("lib.runner.AgentRunner") as MockRunner, patch(
        "agents.canva.tools.make_tools"
    ) as mock_make_tools:
        mock_make_tools.return_value = []
        runner = get_runner(
            "canva",
            canva_access_token="Bearer abc",
            canva_brand_kit_id="kit-99",
        )
    mock_make_tools.assert_called_once_with("abc", default_brand_kit_id="kit-99")
    MockRunner.assert_called_once()
    assert runner is MockRunner.return_value
