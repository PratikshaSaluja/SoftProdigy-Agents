"""Unit tests for pinecone_client singleton."""
import os
from unittest.mock import MagicMock, patch


def test_get_index_returns_index():
    mock_index = MagicMock()
    mock_pc = MagicMock()
    mock_pc.Index.return_value = mock_index

    with patch("lib.pinecone_client._index", None), \
         patch("lib.pinecone_client.Pinecone", return_value=mock_pc):
        from lib.pinecone_client import get_index
        index = get_index()

    assert index is mock_index
    mock_pc.Index.assert_called_once_with(os.environ["PINECONE_INDEX_NAME"])


def test_get_index_reuses_singleton():
    mock_index = MagicMock()

    with patch("lib.pinecone_client._index", mock_index):
        from lib.pinecone_client import get_index
        result = get_index()

    assert result is mock_index
