"""Maps Discord user snowflakes to Keycloak user ids for bot actions."""

from datetime import datetime, timezone

from lib.db import async_session_maker
from lib.models import DiscordUserLink


class DiscordUserLinkRepo:
    async def upsert(self, discord_user_id: str, firebase_uid: str) -> None:
        """Create or replace the link for this Discord user (firebase_uid param kept for API compat)."""
        async with async_session_maker() as session:
            row = await session.get(DiscordUserLink, discord_user_id)
            if row is None:
                row = DiscordUserLink(
                    discord_user_id=discord_user_id,
                    user_id=firebase_uid,
                    updated_at=datetime.now(timezone.utc),
                )
                session.add(row)
            else:
                row.user_id = firebase_uid
                row.updated_at = datetime.now(timezone.utc)
            await session.commit()

    async def get_firebase_uid_for_discord(self, discord_user_id: str) -> str | None:
        async with async_session_maker() as session:
            row = await session.get(DiscordUserLink, discord_user_id)
            if row is None:
                return None
            return row.user_id
