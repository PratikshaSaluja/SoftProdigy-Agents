"""Postgres CRUD for clients."""
from datetime import datetime, timezone

from sqlalchemy import delete, select

from lib.client_models import ClientCreate, ClientUpdate
from lib.db import async_session_maker
from lib.discord_channels import create_text_channel_for_slug, delete_text_channel
from lib.models import Client


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _client_to_dict(row: Client) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "slug": row.slug,
        "industry": row.industry,
        "status": row.status,
        "account_manager": row.account_manager,
        "contract_value": row.contract_value,
        "authorized_users": list(row.authorized_users or []),
        "discord_channel_id": row.discord_channel_id,
        "integrations": row.integrations or {},
        "created_at": row.created_at,
    }


class ClientRepo:
    async def create(self, payload: ClientCreate, user_id: str) -> dict:
        row = Client(
            name=payload.name,
            slug=payload.slug,
            industry=payload.industry,
            status="active",
            account_manager=payload.account_manager,
            contract_value=payload.contract_value,
            authorized_users=[user_id],
            discord_channel_id=None,
            integrations=payload.integrations.model_dump(),
            created_at=_now(),
        )
        async with async_session_maker() as session:
            session.add(row)
            await session.commit()
            await session.refresh(row)

        channel_id = await create_text_channel_for_slug(payload.slug, client_id=row.id)
        if channel_id:
            async with async_session_maker() as session:
                db_row = await session.get(Client, row.id)
                if db_row:
                    db_row.discord_channel_id = channel_id
                    await session.commit()
            row.discord_channel_id = channel_id

        return _client_to_dict(row)

    async def list_for_user(
        self,
        user_id: str,
        *,
        limit: int = 10,
        cursor: str | None = None,
    ) -> dict:
        limit = max(1, min(limit, 50))
        async with async_session_maker() as session:
            stmt = (
                select(Client)
                .where(Client.authorized_users.contains([user_id]))
                .order_by(Client.created_at.desc())
            )
            if cursor:
                cursor_row = await session.get(Client, cursor)
                if cursor_row and user_id in (cursor_row.authorized_users or []):
                    stmt = stmt.where(Client.created_at < cursor_row.created_at)
            stmt = stmt.limit(limit + 1)
            result = await session.execute(stmt)
            rows = list(result.scalars().all())

        has_more = len(rows) > limit
        if has_more:
            rows = rows[:limit]
        items = [_client_to_dict(r) for r in rows]
        next_cursor: str | None = items[-1]["id"] if has_more else None
        return {"items": items, "next_cursor": next_cursor}

    async def get(self, client_id: str, user_id: str) -> dict | None:
        async with async_session_maker() as session:
            row = await session.get(Client, client_id)
            if row is None or user_id not in (row.authorized_users or []):
                return None
            return _client_to_dict(row)

    async def get_by_discord_channel_id(
        self,
        discord_channel_id: str | int,
        user_id: str,
    ) -> dict | None:
        cid = str(discord_channel_id).strip()
        async with async_session_maker() as session:
            stmt = select(Client).where(Client.discord_channel_id == cid).limit(25)
            result = await session.execute(stmt)
            for row in result.scalars().all():
                if user_id in (row.authorized_users or []):
                    return _client_to_dict(row)
        return None

    async def update(self, client_id: str, payload: ClientUpdate, user_id: str) -> dict | None:
        if not await self.assert_access(client_id, user_id):
            return None
        updates = {k: v for k, v in payload.model_dump(exclude_none=True).items()}
        if "integrations" in updates and payload.integrations is not None:
            updates["integrations"] = payload.integrations.model_dump()
        async with async_session_maker() as session:
            row = await session.get(Client, client_id)
            if row is None:
                return None
            for key, value in updates.items():
                if hasattr(row, key):
                    setattr(row, key, value)
            await session.commit()
        return await self.get(client_id, user_id)

    async def list_client_ids_for_user(
        self,
        user_id: str,
        *,
        max_scan: int = 500,
    ) -> list[str]:
        out: list[str] = []
        cursor: str | None = None
        scanned = 0
        while scanned < max_scan:
            page = await self.list_for_user(user_id, limit=50, cursor=cursor)
            items = page.get("items") or []
            for row in items:
                scanned += 1
                cid = row.get("id")
                if cid:
                    out.append(str(cid))
                if scanned >= max_scan:
                    break
            cursor = page.get("next_cursor")
            if not cursor or not items:
                break
        return out

    async def find_clients_by_display_name(
        self,
        display_name: str,
        user_id: str,
        *,
        max_scan: int = 500,
    ) -> list[dict]:
        needle = display_name.strip().casefold()
        if not needle:
            return []
        matches: list[dict] = []
        cursor: str | None = None
        scanned = 0
        while scanned < max_scan:
            page = await self.list_for_user(user_id, limit=50, cursor=cursor)
            items = page.get("items") or []
            for row in items:
                scanned += 1
                nm = (row.get("name") or "").strip().casefold()
                if nm == needle:
                    matches.append(row)
                if scanned >= max_scan:
                    break
            cursor = page.get("next_cursor")
            if not cursor or not items:
                break
        return matches

    async def assert_access(self, client_id: str, user_id: str) -> bool:
        return (await self.get(client_id, user_id)) is not None

    async def delete(self, client_id: str, user_id: str) -> bool:
        row = await self.get(client_id, user_id)
        if not row:
            return False
        ch = row.get("discord_channel_id")
        async with async_session_maker() as session:
            await session.execute(delete(Client).where(Client.id == client_id))
            await session.commit()
        if ch:
            await delete_text_channel(str(ch))
        return True
