"""Tests for Canva agent registry wiring."""

from __future__ import annotations

from unittest.mock import patch

from agents.registry import get_runner


def test_get_runner_canva_returns_none_without_token() -> None:
    assert get_runner("canva", canva_access_token=None) is None
    assert get_runner("canva", canva_access_token="") is None


def test_get_runner_canva_returns_runner_with_token() -> None:
    with patch("agents.canva.runner.CanvaMCPAgentRunner") as MockRunner:
        runner = get_runner(
            "canva",
            canva_access_token="Bearer abc",
            canva_brand_kit_id="kit-99",
        )
    MockRunner.assert_called_once_with(
        access_token="abc",
        brand_kit_id="kit-99",
        model_config=None,
    )
    assert runner is MockRunner.return_value
