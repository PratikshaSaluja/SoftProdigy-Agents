"""Verify Keycloak access tokens via JWKS."""
from __future__ import annotations

import os
import time
from typing import Any

import httpx
from jose import jwt
from jose.exceptions import JWTError

_jwks_cache: dict[str, Any] | None = None
_jwks_fetched_at: float = 0.0
_JWKS_TTL_SECONDS = 3600


def _issuer_base() -> str:
    """Public issuer URL (must match token ``iss`` claim — browser-facing Keycloak host)."""
    url = (os.environ.get("KEYCLOAK_URL") or "http://127.0.0.1:8080").rstrip("/")
    realm = os.environ.get("KEYCLOAK_REALM") or "sp_agents"
    return f"{url}/realms/{realm}"


def _jwks_base() -> str:
    """Internal URL for JWKS fetch (Docker service name when API runs in compose)."""
    url = (
        os.environ.get("KEYCLOAK_INTERNAL_URL")
        or os.environ.get("KEYCLOAK_URL")
        or "http://127.0.0.1:8080"
    ).rstrip("/")
    realm = os.environ.get("KEYCLOAK_REALM") or "sp_agents"
    return f"{url}/realms/{realm}"


def _expected_client_id() -> str:
    return os.environ.get("KEYCLOAK_CLIENT_ID") or "sp-agents-web"


async def _fetch_jwks() -> dict[str, Any]:
    global _jwks_cache, _jwks_fetched_at
    now = time.time()
    if _jwks_cache is not None and (now - _jwks_fetched_at) < _JWKS_TTL_SECONDS:
        return _jwks_cache
    url = f"{_jwks_base()}/protocol/openid-connect/certs"
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        _jwks_cache = resp.json()
        _jwks_fetched_at = now
        return _jwks_cache


def _audience_ok(claims: dict[str, Any]) -> bool:
    expected = _expected_client_id()
    aud = claims.get("aud")
    if isinstance(aud, list):
        return expected in aud
    if isinstance(aud, str):
        return aud == expected
    azp = claims.get("azp")
    return isinstance(azp, str) and azp == expected


async def verify_access_token(token: str) -> dict[str, Any]:
    """Validate JWT signature and claims; return decoded payload."""
    jwks = await _fetch_jwks()
    issuer = _issuer_base()
    try:
        claims = jwt.decode(
            token,
            jwks,
            algorithms=["RS256"],
            audience=_expected_client_id(),
            issuer=issuer,
            options={"verify_aud": False},
        )
    except JWTError as exc:
        print(f"JWTError: {exc}")
        raise ValueError("Invalid or expired token") from exc
    if not _audience_ok(claims):
        print(f"Audience mismatch: expected {_expected_client_id()}, got {claims.get('aud')} or azp {claims.get('azp')}")
        raise ValueError("Invalid token audience")
    sub = claims.get("sub")
    if not sub or not isinstance(sub, str):
        print(f"Missing sub claim: claims={claims}")
        raise ValueError("Token missing sub claim")
    return claims
