"""Create/delete Discord guild text channels for clients (Discord HTTP API v10)."""
from __future__ import annotations

import logging
import os
import re
from typing import Any

import httpx

_log = logging.getLogger(__name__)

_DISCORD_API = "https://discord.com/api/v10"
# GUILD_TEXT
_CHANNEL_TYPE_TEXT = 0
_OVERWRITE_ROLE = 0
_OVERWRITE_MEMBER = 1

# https://discord.com/developers/docs/topics/permissions
_PERM_VIEW_CHANNEL = 1 << 10
_PERM_SEND_MESSAGES = 1 << 11
_PERM_EMBED_LINKS = 1 << 14
_PERM_ATTACH_FILES = 1 << 15
_PERM_READ_MESSAGE_HISTORY = 1 << 16
_PERM_ADD_REACTIONS = 1 << 6
_PERM_USE_EXTERNAL_EMOJIS = 1 << 18

# Bot + humans working in the channel
_DEFAULT_MEMBER_ALLOW = (
    _PERM_VIEW_CHANNEL
    | _PERM_SEND_MESSAGES
    | _PERM_EMBED_LINKS
    | _PERM_ATTACH_FILES
    | _PERM_READ_MESSAGE_HISTORY
    | _PERM_ADD_REACTIONS
    | _PERM_USE_EXTERNAL_EMOJIS
)

_bot_user_id_cache: str | None = None


def _bot_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bot {token}",
        "Content-Type": "application/json",
    }


def sanitize_slug_for_channel_name(slug: str) -> str:
    """Discord channel names: lowercase, alphanumerics + hyphens; max 100 chars."""
    s = (slug or "").strip().lower()
    s = re.sub(r"[^a-z0-9\-]", "-", s)
    s = re.sub(r"-+", "-", s).strip("-")
    if not s:
        s = "client"
    return s[:100]


def _guild_and_token() -> tuple[str | None, str | None]:
    guild = (os.environ.get("DISCORD_GUILD_ID") or "").strip()
    token = (os.environ.get("DISCORD_BOT_TOKEN") or "").strip()
    if not guild or not token:
        return None, None
    return guild, token


def _env_flag(name: str, default: bool) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def _access_role_ids() -> list[str]:
    raw = (os.environ.get("DISCORD_CLIENT_CHANNEL_ACCESS_ROLE_IDS") or "").strip()
    if not raw:
        return []
    return [p.strip() for p in raw.split(",") if p.strip()]


async def _resolve_bot_user_id(http: httpx.AsyncClient, token: str) -> str | None:
    global _bot_user_id_cache
    if _bot_user_id_cache:
        return _bot_user_id_cache
    try:
        r = await http.get(
            f"{_DISCORD_API}/users/@me",
            headers=_bot_headers(token),
            timeout=15.0,
        )
    except Exception as e:
        _log.warning("Discord GET /users/@me failed: %s", e)
        return None
    if r.status_code != 200:
        _log.warning("Discord GET /users/@me: %s %s", r.status_code, r.text[:200])
        return None
    uid = r.json().get("id")
    if uid:
        _bot_user_id_cache = str(uid)
        return _bot_user_id_cache
    return None


def _private_channel_overwrites(
    guild_id: str,
    bot_user_id: str,
    access_role_ids: list[str],
) -> list[dict[str, Any]]:
    """Hide channel from @everyone; allow bot + listed roles."""
    deny_all_view = str(_PERM_VIEW_CHANNEL)
    allow_members = str(_DEFAULT_MEMBER_ALLOW)
    overwrites: list[dict[str, Any]] = [
        {
            "id": guild_id,
            "type": _OVERWRITE_ROLE,
            "allow": "0",
            "deny": deny_all_view,
        },
        {
            "id": bot_user_id,
            "type": _OVERWRITE_MEMBER,
            "allow": allow_members,
            "deny": "0",
        },
    ]
    for rid in access_role_ids:
        overwrites.append(
            {
                "id": rid,
                "type": _OVERWRITE_ROLE,
                "allow": allow_members,
                "deny": "0",
            }
        )
    return overwrites


async def create_text_channel_for_slug(slug: str, *, client_id: str) -> str | None:
    """Create a text channel named from ``slug``. Returns channel snowflake id, or None if skipped/failed."""
    guild_id, token = _guild_and_token()
    if not guild_id or not token:
        _log.debug("DISCORD_GUILD_ID or DISCORD_BOT_TOKEN unset; skipping channel create")
        return None

    base = sanitize_slug_for_channel_name(slug)
    names_to_try = [base]
    suffix = re.sub(r"[^a-z0-9\-]", "-", client_id.strip().lower())[:12]
    if suffix and f"{base}-{suffix}" not in names_to_try:
        short = f"{base}-{suffix}"[:100]
        names_to_try.append(short)

    parent = (os.environ.get("DISCORD_CLIENT_CHANNELS_CATEGORY_ID") or "").strip() or None
    private = _env_flag("DISCORD_CLIENT_CHANNELS_PRIVATE", True)
    role_ids = _access_role_ids()
    if private and not role_ids:
        _log.warning(
            "DISCORD_CLIENT_CHANNELS_PRIVATE is on but DISCORD_CLIENT_CHANNEL_ACCESS_ROLE_IDS is empty — "
            "only the bot (and Discord admins) can see new client channels until you set staff role id(s)."
        )

    async with httpx.AsyncClient() as http:
        bot_uid: str | None = None
        if private:
            bot_uid = await _resolve_bot_user_id(http, token)
            if not bot_uid:
                _log.error("Could not resolve bot user id; cannot create private channel")
                return None

        last_err: str | None = None
        for name in names_to_try:
            body: dict[str, Any] = {"name": name, "type": _CHANNEL_TYPE_TEXT}
            if parent:
                body["parent_id"] = parent
            if private and bot_uid:
                body["permission_overwrites"] = _private_channel_overwrites(
                    guild_id, bot_uid, role_ids
                )
            try:
                r = await http.post(
                    f"{_DISCORD_API}/guilds/{guild_id}/channels",
                    headers=_bot_headers(token),
                    json=body,
                    timeout=30.0,
                )
            except Exception as e:
                _log.warning("Discord create channel request failed: %s", e)
                return None
            if r.status_code == 201:
                data = r.json()
                cid = data.get("id")
                if cid:
                    _log.info("Created Discord channel %s for client %s", cid, client_id)
                    return str(cid)
            err_txt = r.text[:500] if r.text else getattr(r, "reason_phrase", "") or ""
            last_err = f"{r.status_code} {err_txt}"
            _log.warning("Discord create channel name=%r failed: %s", name, last_err)

    _log.error("Could not create Discord channel for client %s slug=%r: %s", client_id, slug, last_err)
    return None


async def delete_text_channel(channel_id: str) -> bool:
    """Delete a channel by id. Returns True if deleted or already gone."""
    _, token = _guild_and_token()
    if not token:
        _log.debug("DISCORD_BOT_TOKEN unset; skipping channel delete")
        return False
    cid = (channel_id or "").strip()
    if not cid:
        return True

    async with httpx.AsyncClient() as http:
        try:
            r = await http.delete(
                f"{_DISCORD_API}/channels/{cid}",
                headers=_bot_headers(token),
                timeout=30.0,
            )
        except Exception as e:
            _log.warning("Discord delete channel %s failed: %s", cid, e)
            return False
        if r.status_code in (200, 204):
            _log.info("Deleted Discord channel %s", cid)
            return True
        if r.status_code == 404:
            _log.info("Discord channel %s already gone (404)", cid)
            return True
        _log.warning("Discord delete channel %s: %s %s", cid, r.status_code, r.text[:300])
        return False
