"""Tests for Canva OAuth helpers."""

from __future__ import annotations

import base64
import hashlib

from lib.canva_oauth import build_authorize_url, generate_pkce_pair, generate_state


def test_generate_pkce_pair_challenge_matches_verifier() -> None:
    verifier, challenge = generate_pkce_pair()
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    assert challenge == expected
    assert 43 <= len(verifier) <= 128


def test_build_authorize_url_includes_required_params(monkeypatch) -> None:
    monkeypatch.setenv("CANVA_CLIENT_ID", "client-123")
    monkeypatch.setenv("CANVA_CLIENT_SECRET", "secret")
    monkeypatch.setenv("CANVA_REDIRECT_URI", "http://localhost:8000/integrations/canva/callback")

    url = build_authorize_url(state="state-abc", code_challenge="challenge-xyz")
    assert "client_id=client-123" in url
    assert "state=state-abc" in url
    assert "code_challenge=challenge-xyz" in url
    assert "response_type=code" in url
    assert "design%3Acontent%3Aread" in url


def test_generate_state_is_unique() -> None:
    assert generate_state() != generate_state()
