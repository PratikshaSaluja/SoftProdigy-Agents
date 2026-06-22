"""Tests for auto-routing to the Canva agent."""

from __future__ import annotations

import pytest

from lib.agent_router import _KNOWN_RUNNERS, _heuristic_route


_CATALOG = [
    {"id": "canva", "name": "Canva", "description": "Designs", "enabled": True},
    {"id": "client_agent", "name": "Client", "description": "CRM", "enabled": True},
]


def _allowed() -> set[str]:
    return {a["id"] for a in _CATALOG}


@pytest.mark.parametrize(
    "message",
    [
        "Create a Canva social post from our brand template",
        "Autofill the design template in canva",
        "Export design as PDF from Canva",
    ],
)
def test_heuristic_routes_canva_when_token_available(message: str) -> None:
    result = _heuristic_route(
        message,
        has_google=False,
        has_asana=False,
        has_ghl=False,
        has_semrush=False,
        has_canva=True,
        has_microsoft=False,
        allowed=_allowed(),
    )
    assert result == "canva"


def test_heuristic_skips_canva_without_token() -> None:
    result = _heuristic_route(
        "Create a Canva design",
        has_google=False,
        has_asana=False,
        has_ghl=False,
        has_semrush=False,
        has_canva=False,
        has_microsoft=False,
        allowed=_allowed(),
    )
    assert result is None


def test_canva_in_known_runners() -> None:
    assert "canva" in _KNOWN_RUNNERS
