"""Unit tests for Whisper transcription — OpenAI client is mocked."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.mark.asyncio
async def test_transcribe_audio_returns_text():
    mock_response = MagicMock()
    mock_response.text = "Hello from Whisper"

    mock_transcriptions = AsyncMock(return_value=mock_response)
    mock_client = MagicMock()
    mock_client.audio.transcriptions.create = mock_transcriptions

    with patch("lib.whisper._get_client", return_value=mock_client):
        from lib.whisper import transcribe_audio
        result = await transcribe_audio(b"fake-audio-bytes", "meeting.mp3")

    assert result == "Hello from Whisper"
    mock_transcriptions.assert_awaited_once()
    call_kwargs = mock_transcriptions.call_args.kwargs
    assert call_kwargs["model"] == "whisper-1"


@pytest.mark.asyncio
async def test_transcribe_audio_default_filename():
    mock_response = MagicMock()
    mock_response.text = "Transcript"

    mock_transcriptions = AsyncMock(return_value=mock_response)
    mock_client = MagicMock()
    mock_client.audio.transcriptions.create = mock_transcriptions

    with patch("lib.whisper._get_client", return_value=mock_client):
        from lib.whisper import transcribe_audio
        result = await transcribe_audio(b"audio")

    assert result == "Transcript"
    file_arg = mock_transcriptions.call_args.kwargs["file"]
    assert file_arg.name == "recording.mp3"
