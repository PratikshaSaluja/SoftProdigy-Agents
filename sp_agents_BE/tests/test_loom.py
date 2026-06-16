"""Unit tests for Loom transcript fetching — httpx is mocked."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


def test_extract_video_id_standard():
    from lib.loom import _extract_video_id
    assert _extract_video_id("https://www.loom.com/share/abc123def456") == "abc123def456"


def test_extract_video_id_with_query_params():
    from lib.loom import _extract_video_id
    assert _extract_video_id("https://www.loom.com/share/abc123?sid=xyz") == "abc123"


def test_extract_video_id_invalid():
    from lib.loom import _extract_video_id
    with pytest.raises(ValueError, match="Cannot extract Loom video ID"):
        _extract_video_id("https://www.example.com/not-loom")


@pytest.mark.asyncio
async def test_fetch_loom_transcript_joins_sentences():
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {
        "transcript": {
            "sentences": [
                {"raw_sentence": "Hello world."},
                {"raw_sentence": "This is a test."},
            ]
        }
    }

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)
    mock_client.get = AsyncMock(return_value=mock_response)

    with patch("lib.loom.httpx.AsyncClient", return_value=mock_client):
        with patch.dict("os.environ", {"LOOM_API_KEY": "test-key"}):
            from lib.loom import fetch_loom_transcript
            result = await fetch_loom_transcript("https://www.loom.com/share/abc123")

    assert result == "Hello world. This is a test."


@pytest.mark.asyncio
async def test_fetch_loom_transcript_empty_sentences():
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {"transcript": {"sentences": []}}

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)
    mock_client.get = AsyncMock(return_value=mock_response)

    with patch("lib.loom.httpx.AsyncClient", return_value=mock_client):
        with patch.dict("os.environ", {"LOOM_API_KEY": "test-key"}):
            from lib.loom import fetch_loom_transcript
            result = await fetch_loom_transcript("https://www.loom.com/share/abc123")

    assert result == ""
