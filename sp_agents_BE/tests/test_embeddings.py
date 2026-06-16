"""Unit tests for embeddings wrapper."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.mark.asyncio
async def test_embed_text_returns_vector():
    mock_response = MagicMock()
    mock_response.data = [MagicMock(embedding=[0.1] * 1536)]

    mock_client = AsyncMock()
    mock_client.embeddings.create = AsyncMock(return_value=mock_response)

    with patch("lib.embeddings._get_client", return_value=mock_client):
        from lib.embeddings import embed_text
        result = await embed_text("test content")

    assert len(result) == 1536
    assert result[0] == 0.1
    mock_client.embeddings.create.assert_awaited_once_with(
        model="text-embedding-3-small",
        input="test content",
    )


@pytest.mark.asyncio
async def test_embed_text_reuses_client():
    mock_response = MagicMock()
    mock_response.data = [MagicMock(embedding=[0.5] * 1536)]
    mock_client = AsyncMock()
    mock_client.embeddings.create = AsyncMock(return_value=mock_response)

    with patch("lib.embeddings._client", mock_client):
        from lib.embeddings import embed_text
        await embed_text("hello")
        await embed_text("world")

    assert mock_client.embeddings.create.await_count == 2
