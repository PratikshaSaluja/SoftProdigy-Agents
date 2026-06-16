"""Transcribe audio bytes using OpenAI Whisper (whisper-1)."""
import io
import os

from openai import AsyncOpenAI

_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(api_key=os.environ["OPENAI_API_KEY"])
    return _client


async def transcribe_audio(audio_bytes: bytes, filename: str = "recording.mp3") -> str:
    """Return the transcript text for the given raw audio bytes.

    The filename extension is used by Whisper as a format hint (e.g. .mp3, .m4a, .wav).
    """
    client = _get_client()
    audio_file = io.BytesIO(audio_bytes)
    audio_file.name = filename
    response = await client.audio.transcriptions.create(
        model="whisper-1",
        file=audio_file,
    )
    return response.text
