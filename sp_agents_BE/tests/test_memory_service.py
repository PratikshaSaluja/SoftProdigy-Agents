"""Unit tests for MemoryService — Postgres and Pinecone are mocked."""
import pytest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from lib.client_models import MemoryWrite
from lib.memory_service import MemoryService
from lib.models import ClientMemory


@pytest.fixture
def mock_session():
    session = AsyncMock()
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=session)
    cm.__aexit__ = AsyncMock(return_value=None)
    with patch("lib.memory_service.async_session_maker", return_value=cm):
        yield session


@pytest.mark.asyncio
async def test_write_memory_persists_to_postgres(mock_session, monkeypatch):
    monkeypatch.delenv("PINECONE_API_KEY", raising=False)
    with patch(
        "lib.memory_service.build_chunks_for_write",
        AsyncMock(return_value=[MagicMock(text="note", chunk_key="0")]),
    ):
        async def refresh(row):
            row.id = "mem-1"

        mock_session.refresh = AsyncMock(side_effect=refresh)
        svc = MemoryService()
        payload = MemoryWrite(
            client_id="client-1",
            source_kind="text",
            source_ref="Client is behind on content approvals.",
            tags=["approvals"],
        )
        result = await svc.write(payload)

    assert result["id"] == "mem-1"
    assert result["client_id"] == "client-1"
    mock_session.add.assert_called_once()
    mock_session.commit.assert_awaited()


@pytest.mark.asyncio
async def test_list_for_client(mock_session):
    now = datetime.now(timezone.utc)
    row = ClientMemory(
        id="mem-1",
        client_id="client-1",
        type="context",
        source_kind="text",
        source_ref="hello",
        content="",
        agent_id="manual",
        tags=[],
        source="manual",
        created_at=now,
    )
    result_mock = MagicMock()
    result_mock.scalars.return_value.all.return_value = [row]
    mock_session.execute = AsyncMock(return_value=result_mock)

    svc = MemoryService()
    rows = await svc.list_for_client("client-1")
    assert len(rows) == 1
    assert rows[0]["source_ref"] == "hello"
