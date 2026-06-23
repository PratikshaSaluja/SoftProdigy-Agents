"""Postgres CRUD operations for conversations and messages."""
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, select

from lib.db import async_session_maker
from lib.models import Conversation, Message


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _conversation_to_dict(row: Conversation) -> dict:
    return {
        "id": row.id,
        "user_id": row.user_id,
        "title": row.title,
        "agent_id": row.agent_id,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _message_to_dict(row: Message) -> dict:
    return {
        "id": row.id,
        "conversation_id": row.conversation_id,
        "role": row.role,
        "content": row.content,
        "agent_id": row.agent_id,
        "created_at": row.created_at,
    }


class ChatRepo:
    async def create_conversation(self, user_id: str, title: str) -> dict:
        now = _now()
        row = Conversation(
            user_id=user_id,
            title=title,
            agent_id=None,
            created_at=now,
            updated_at=now,
        )
        async with async_session_maker() as session:
            session.add(row)
            await session.commit()
            await session.refresh(row)
        return _conversation_to_dict(row)

    async def list_conversations(
        self,
        user_id: str,
        *,
        limit: int = 10,
        cursor: str | None = None,
    ) -> dict:
        limit = max(1, min(limit, 50))
        async with async_session_maker() as session:
            stmt = (
                select(Conversation)
                .where(Conversation.user_id == user_id)
                .order_by(Conversation.updated_at.desc())
            )
            if cursor:
                cursor_row = await session.get(Conversation, cursor)
                if cursor_row and cursor_row.user_id == user_id:
                    stmt = stmt.where(Conversation.updated_at < cursor_row.updated_at)
            stmt = stmt.limit(limit + 1)
            result = await session.execute(stmt)
            rows = list(result.scalars().all())

        has_more = len(rows) > limit
        if has_more:
            rows = rows[:limit]
        items = [_conversation_to_dict(r) for r in rows]
        next_cursor: str | None = items[-1]["id"] if has_more else None
        return {"items": items, "next_cursor": next_cursor}

    async def get_conversation(self, conversation_id: str, user_id: str) -> dict | None:
        async with async_session_maker() as session:
            row = await session.get(Conversation, conversation_id)
            if row is None or row.user_id != user_id:
                return None
            return _conversation_to_dict(row)

    async def update_conversation(self, conversation_id: str, **fields: Any) -> None:
        async with async_session_maker() as session:
            row = await session.get(Conversation, conversation_id)
            if row is None:
                return
            for key, value in fields.items():
                if hasattr(row, key):
                    setattr(row, key, value)
            row.updated_at = _now()
            await session.commit()

    async def delete_conversation(self, conversation_id: str) -> None:
        async with async_session_maker() as session:
            await session.execute(
                delete(Message).where(Message.conversation_id == conversation_id)
            )
            await session.execute(
                delete(Conversation).where(Conversation.id == conversation_id)
            )
            await session.commit()

    async def delete_all_conversations(self, user_id: str) -> None:
        async with async_session_maker() as session:
            stmt = select(Conversation.id).where(Conversation.user_id == user_id)
            result = await session.execute(stmt)
            conversation_ids = result.scalars().all()
            
            if not conversation_ids:
                return

            await session.execute(
                delete(Message).where(Message.conversation_id.in_(conversation_ids))
            )
            await session.execute(
                delete(Conversation).where(Conversation.user_id == user_id)
            )
            await session.commit()

    async def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str | dict,
        agent_id: str | None,
    ) -> dict:
        row = Message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            agent_id=agent_id,
            created_at=_now(),
        )
        async with async_session_maker() as session:
            session.add(row)
            await session.commit()
            await session.refresh(row)
        return _message_to_dict(row)

    async def list_messages(self, conversation_id: str) -> list[dict]:
        async with async_session_maker() as session:
            stmt = (
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.created_at.asc())
            )
            result = await session.execute(stmt)
            rows = result.scalars().all()
        return [_message_to_dict(r) for r in rows]
