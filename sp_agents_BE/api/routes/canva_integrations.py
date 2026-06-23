"""Canva OAuth connect/disconnect for per-user tokens."""

from __future__ import annotations

import logging
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse

from api.dependencies import get_current_user
from lib.canva_oauth import (
    build_authorize_url,
    canva_redirect_uri,
    canva_scopes,
    exchange_authorization_code,
    frontend_url,
    generate_pkce_pair,
    generate_state,
    oauth_configured,
)
from lib.canva_oauth_repo import CanvaOAuthRepo

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/integrations/canva", tags=["integrations"])


@router.get("/status")
async def canva_status(user_id: str = Depends(get_current_user)) -> dict:
    connected = await CanvaOAuthRepo().is_connected(user_id)
    return {
        "connected": connected,
        "oauth_configured": oauth_configured(),
        "redirect_uri": canva_redirect_uri(),
        "scopes": canva_scopes(),
    }


@router.post("/start")
async def canva_start_oauth(user_id: str = Depends(get_current_user)) -> dict:
    if not oauth_configured():
        raise HTTPException(
            status_code=503,
            detail=(
                "Canva OAuth is not configured on the server. "
                "Set CANVA_CLIENT_ID, CANVA_CLIENT_SECRET, and CANVA_REDIRECT_URI."
            ),
        )
    code_verifier, code_challenge = generate_pkce_pair()
    state = generate_state()
    await CanvaOAuthRepo().create_oauth_state(
        user_id=user_id,
        state=state,
        code_verifier=code_verifier,
    )
    return {"authorize_url": build_authorize_url(state=state, code_challenge=code_challenge)}


def _canva_error_redirect(*, error: str, description: str | None = None) -> RedirectResponse:
    msg = description or error
    error_url = (
        f"{frontend_url()}/admin/chats?"
        f"canva_error=1&canva_error_msg={quote(msg, safe='')}"
    )
    return RedirectResponse(url=error_url, status_code=302)


@router.get("/callback")
async def canva_oauth_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
) -> RedirectResponse:
    success_url = f"{frontend_url()}/admin/chats?canva_connected=1"
    error_url = f"{frontend_url()}/admin/chats?canva_error=1"

    if error:
        logger.warning(
            "Canva OAuth error from provider: %s — %s (redirect_uri=%s, scopes=%s)",
            error,
            error_description or "",
            canva_redirect_uri(),
            canva_scopes(),
        )
        return _canva_error_redirect(error=error, description=error_description)

    if not code or not state:
        return RedirectResponse(url=error_url, status_code=302)

    consumed = await CanvaOAuthRepo().consume_oauth_state(state)
    if consumed is None:
        logger.warning("Canva OAuth callback with unknown or expired state")
        return RedirectResponse(url=error_url, status_code=302)

    user_id, code_verifier = consumed
    try:
        token_payload = await exchange_authorization_code(code=code, code_verifier=code_verifier)
        await CanvaOAuthRepo().upsert_tokens(user_id, token_payload)
    except Exception as exc:
        logger.exception("Canva OAuth token exchange failed: %s", exc)
        return RedirectResponse(url=error_url, status_code=302)

    return RedirectResponse(url=success_url, status_code=302)


@router.delete("", status_code=204)
async def canva_disconnect(user_id: str = Depends(get_current_user)) -> None:
    await CanvaOAuthRepo().delete_tokens(user_id)
