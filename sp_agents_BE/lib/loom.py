"""Fetch transcript from a Loom video URL using the Loom API v1."""
import os
import re

import httpx

_LOOM_API_BASE = "https://api.loom.com/v1"


def _extract_video_id(url: str) -> str:
    """Extract the Loom video ID from a share URL.

    Supports: https://www.loom.com/share/<id> and https://www.loom.com/share/<id>?sid=...
    """
    match = re.search(r"/share/([a-f0-9A-F]+)", url)
    if not match:
        raise ValueError(f"Cannot extract Loom video ID from URL: {url}")
    return match.group(1)


async def fetch_loom_transcript(loom_url: str) -> str:
    """Return the full transcript text for the given Loom share URL.

    Sentences are joined with a single space. Returns an empty string if
    no sentences are present in the response.

    Requires LOOM_API_KEY environment variable.
    """
    video_id = _extract_video_id(loom_url)
    api_key = os.environ["LOOM_API_KEY"]

    async with httpx.AsyncClient(timeout=httpx.Timeout(10.0)) as client:
        response = await client.get(
            f"{_LOOM_API_BASE}/transcripts/{video_id}",
            headers={"Authorization": f"Bearer {api_key}"},
        )
        response.raise_for_status()
        data = response.json()

    sentences = data.get("transcript", {}).get("sentences", [])
    return " ".join(s.get("raw_sentence", "") for s in sentences)
