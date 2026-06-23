"""Canva Connect OAuth 2.0 helpers (authorization code + PKCE)."""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx

CANVA_AUTHORIZE_URL = "https://www.canva.com/api/oauth/authorize"
CANVA_TOKEN_URL = "https://api.canva.com/rest/v1/oauth/token"

_DEFAULT_CANVA_SCOPES = (
    "design:content:read design:content:write brandtemplate:content:read asset:read"
)


def canva_scopes() -> str:
    raw = os.environ.get("CANVA_SCOPES") or _DEFAULT_CANVA_SCOPES
    return _strip_quotes(raw)


def _strip_quotes(value: str) -> str:
    s = value.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        return s[1:-1].strip()
    return s


def canva_client_id() -> str:
    return _strip_quotes(os.environ.get("CANVA_CLIENT_ID") or "")


def canva_client_secret() -> str:
    return _strip_quotes(os.environ.get("CANVA_CLIENT_SECRET") or "")


def canva_redirect_uri() -> str:
    raw = os.environ.get("CANVA_REDIRECT_URI") or "http://localhost:8000/integrations/canva/callback"
    return _strip_quotes(raw)


def frontend_url() -> str:
    raw = os.environ.get("FRONTEND_URL") or ""
    if raw.strip():
        return raw.strip().rstrip("/")
    cors = os.environ.get("CORS_ORIGINS") or "http://localhost:3873"
    return cors.split(",")[0].strip().rstrip("/")


def oauth_configured() -> bool:
    return bool(canva_client_id() and canva_client_secret() and canva_redirect_uri())


def generate_pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(96)).decode().rstrip("=")
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).decode().rstrip("=")
    return verifier, challenge


def generate_state() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(96)).decode().rstrip("=")


def build_authorize_url(*, state: str, code_challenge: str) -> str:
    params = {
        "code_challenge": code_challenge,
        "code_challenge_method": "s256",
        "scope": canva_scopes(),
        "response_type": "code",
        "client_id": canva_client_id(),
        "state": state,
        "redirect_uri": canva_redirect_uri(),
    }
    return f"{CANVA_AUTHORIZE_URL}?{urlencode(params)}"


def expires_at_from_token_response(payload: dict[str, Any]) -> datetime:
    seconds = int(payload.get("expires_in") or 3600)
    return datetime.now(timezone.utc) + timedelta(seconds=max(seconds - 60, 60))


async def exchange_authorization_code(*, code: str, code_verifier: str) -> dict[str, Any]:
    client_id = canva_client_id()
    client_secret = canva_client_secret()
    redirect_uri = canva_redirect_uri()
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            CANVA_TOKEN_URL,
            auth=(client_id, client_secret),
            data={
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": code_verifier,
                "redirect_uri": redirect_uri,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()


async def refresh_access_token(*, refresh_token: str) -> dict[str, Any]:
    client_id = canva_client_id()
    client_secret = canva_client_secret()
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            CANVA_TOKEN_URL,
            auth=(client_id, client_secret),
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()
