"""Persist Canva OAuth state and per-user tokens."""

from __future__ import annotations

import os
from datetime import datetime, timezone

from sqlalchemy import delete, select

from lib.canva_oauth import expires_at_from_token_response, refresh_access_token
from lib.db import async_session_maker
from lib.models import CanvaOAuthState, UserCanvaToken


def _env_canva_access_token() -> str | None:
    raw = os.environ.get("CANVA_ACCESS_TOKEN") or ""
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    return s or None


class CanvaOAuthRepo:
    async def create_oauth_state(self, *, user_id: str, state: str, code_verifier: str) -> None:
        async with async_session_maker() as session:
            await session.execute(delete(CanvaOAuthState).where(CanvaOAuthState.user_id == user_id))
            session.add(
                CanvaOAuthState(
                    state=state,
                    user_id=user_id,
                    code_verifier=code_verifier,
                )
            )
            await session.commit()

    async def consume_oauth_state(self, state: str) -> tuple[str, str] | None:
        async with async_session_maker() as session:
            row = await session.get(CanvaOAuthState, state)
            if row is None:
                return None
            user_id = row.user_id
            code_verifier = row.code_verifier
            await session.delete(row)
            await session.commit()
            return user_id, code_verifier

    async def upsert_tokens(self, user_id: str, token_payload: dict) -> None:
        access = str(token_payload.get("access_token") or "").strip()
        refresh = str(token_payload.get("refresh_token") or "").strip()
        if not access or not refresh:
            raise ValueError("Canva token response missing access_token or refresh_token")
        expires_at = expires_at_from_token_response(token_payload)
        async with async_session_maker() as session:
            row = await session.get(UserCanvaToken, user_id)
            if row is None:
                session.add(
                    UserCanvaToken(
                        user_id=user_id,
                        access_token=access,
                        refresh_token=refresh,
                        expires_at=expires_at,
                    )
                )
            else:
                row.access_token = access
                row.refresh_token = refresh
                row.expires_at = expires_at
                row.updated_at = datetime.now(timezone.utc)
            await session.commit()

    async def delete_tokens(self, user_id: str) -> bool:
        async with async_session_maker() as session:
            row = await session.get(UserCanvaToken, user_id)
            if row is None:
                return False
            await session.delete(row)
            await session.commit()
            return True

    async def is_connected(self, user_id: str) -> bool:
        async with async_session_maker() as session:
            row = await session.get(UserCanvaToken, user_id)
            return row is not None

    async def get_valid_access_token(self, user_id: str) -> str | None:
        async with async_session_maker() as session:
            row = await session.get(UserCanvaToken, user_id)
            if row is None:
                return None
            now = datetime.now(timezone.utc)
            if row.expires_at > now:
                return row.access_token

            try:
                payload = await refresh_access_token(refresh_token=row.refresh_token)
            except Exception:
                await session.delete(row)
                await session.commit()
                return None

            access = str(payload.get("access_token") or "").strip()
            refresh = str(payload.get("refresh_token") or row.refresh_token).strip()
            if not access:
                await session.delete(row)
                await session.commit()
                return None

            row.access_token = access
            row.refresh_token = refresh
            row.expires_at = expires_at_from_token_response(payload)
            row.updated_at = now
            await session.commit()
            return access

    async def list_connected_user_ids(self) -> list[str]:
        async with async_session_maker() as session:
            result = await session.execute(select(UserCanvaToken.user_id))
            return [str(r[0]) for r in result.all()]


async def resolve_canva_access_token(
    user_id: str,
    *,
    header_token: str | None = None,
    body_token: str | None = None,
) -> str | None:
    """Header/body override, then per-user OAuth token, then server env fallback."""
    for raw in (header_token, body_token):
        if raw and raw.strip():
            return raw.strip()
    stored = await CanvaOAuthRepo().get_valid_access_token(user_id)
    if stored:
        return stored
    return _env_canva_access_token()
