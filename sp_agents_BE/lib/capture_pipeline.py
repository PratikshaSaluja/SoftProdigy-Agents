"""Capture pipeline — resolves input to transcript, runs Operations Brain, returns structured result."""
import base64

from agents.operations_brain.agent import build_runner
from agents.operations_brain.tools import CaptureSession
from lib.client_models import CaptureRequest, CaptureResponse
from lib.client_repo import ClientRepo
from lib.loom import fetch_loom_transcript
from lib.whisper import transcribe_audio


async def run_capture(request: CaptureRequest, user_id: str) -> CaptureResponse:
    """Run the full capture pipeline for the given request.

    Raises:
        PermissionError: If user_id does not have access to the client.
        ValueError: If no transcript source is provided.
    """
    if not await ClientRepo().assert_access(request.client_id, user_id):
        raise PermissionError(f"Access denied to client {request.client_id}")

    transcript = await _resolve_transcript(request)

    session = CaptureSession(client_id=request.client_id)
    runner = build_runner(session)

    prompt = f"Client ID: {request.client_id}\n\n{transcript}"
    try:
        result = await runner.run(prompt, client_id=request.client_id)
    except ValueError as exc:
        raise RuntimeError(f"Agent pipeline error: {exc}") from exc

    summary = result.get("summary", "") if isinstance(result, dict) else str(result)

    return CaptureResponse(
        transcript=transcript,
        summary=summary,
        memories_written=session.memories_written,
        proposed_actions=session.proposed_actions,
    )


async def _resolve_transcript(request: CaptureRequest) -> str:
    """Resolve the capture request to a plain-text transcript."""
    if request.text:
        return request.text
    if request.loom_url:
        return await fetch_loom_transcript(request.loom_url)
    if request.audio_base64:
        audio_bytes = base64.b64decode(request.audio_base64)
        filename = request.audio_filename or "recording.mp3"
        return await transcribe_audio(audio_bytes, filename)
    raise ValueError("Must provide text, loom_url, or audio_base64")
