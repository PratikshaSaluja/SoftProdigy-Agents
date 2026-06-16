"""Unit tests for capture pipeline — all external deps are mocked."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from lib.client_models import CaptureRequest, CaptureResponse, ProposedAction


@pytest.fixture
def mock_access_ok():
    with patch("lib.capture_pipeline.ClientRepo") as MockRepo:
        MockRepo.return_value.assert_access = AsyncMock(return_value=True)
        yield MockRepo


@pytest.fixture
def mock_access_denied():
    with patch("lib.capture_pipeline.ClientRepo") as MockRepo:
        MockRepo.return_value.assert_access = AsyncMock(return_value=False)
        yield MockRepo


@pytest.fixture
def mock_runner_factory():
    """Patches build_runner to return a runner that yields a known summary."""
    with patch("lib.capture_pipeline.build_runner") as mock_build:
        mock_runner = MagicMock()
        mock_runner.run = AsyncMock(return_value={"summary": "Client is growing. Tasks proposed."})
        mock_build.return_value = mock_runner
        yield mock_build


@pytest.mark.asyncio
async def test_run_capture_text_input(mock_access_ok, mock_runner_factory):
    from lib.capture_pipeline import run_capture
    request = CaptureRequest(client_id="client-1", text="Meeting notes about Q2 goals")
    result = await run_capture(request, user_id="user-1")

    assert isinstance(result, CaptureResponse)
    assert result.transcript == "Meeting notes about Q2 goals"
    assert result.summary == "Client is growing. Tasks proposed."


@pytest.mark.asyncio
async def test_run_capture_access_denied(mock_access_denied):
    from lib.capture_pipeline import run_capture
    request = CaptureRequest(client_id="client-1", text="Notes")
    with pytest.raises(PermissionError, match="Access denied"):
        await run_capture(request, user_id="unauthorized-user")


@pytest.mark.asyncio
async def test_run_capture_loom_input(mock_access_ok, mock_runner_factory):
    with patch("lib.capture_pipeline.fetch_loom_transcript", new_callable=AsyncMock) as mock_loom:
        mock_loom.return_value = "Loom transcript text"
        from lib.capture_pipeline import run_capture
        request = CaptureRequest(
            client_id="client-1",
            loom_url="https://www.loom.com/share/abc123",
        )
        result = await run_capture(request, user_id="user-1")

    mock_loom.assert_awaited_once_with("https://www.loom.com/share/abc123")
    assert result.transcript == "Loom transcript text"


@pytest.mark.asyncio
async def test_run_capture_audio_input(mock_access_ok, mock_runner_factory):
    import base64
    audio_bytes = b"fake-audio"
    encoded = base64.b64encode(audio_bytes).decode()

    with patch("lib.capture_pipeline.transcribe_audio", new_callable=AsyncMock) as mock_whisper:
        mock_whisper.return_value = "Whisper transcript"
        from lib.capture_pipeline import run_capture
        request = CaptureRequest(
            client_id="client-1",
            audio_base64=encoded,
            audio_filename="call.mp3",
        )
        result = await run_capture(request, user_id="user-1")

    mock_whisper.assert_awaited_once_with(audio_bytes, "call.mp3")
    assert result.transcript == "Whisper transcript"


@pytest.mark.asyncio
async def test_run_capture_no_input_raises(mock_access_ok):
    from lib.capture_pipeline import run_capture
    request = CaptureRequest(client_id="client-1")  # no text, loom_url, or audio_base64
    with pytest.raises(ValueError, match="Must provide"):
        await run_capture(request, user_id="user-1")


@pytest.mark.asyncio
async def test_run_capture_proposed_actions_included(mock_access_ok):
    """Proposed actions written by the agent tools appear in the response."""
    from agents.operations_brain.tools import CaptureSession

    def fake_build_runner(session: CaptureSession):
        # Simulate the agent writing a proposed action during its run
        async def fake_run(prompt, client_id):
            session.proposed_actions.append(
                ProposedAction(action_type="create_task", description="Update Asana", priority="high")
            )
            session.memories_written = 2
            return {"summary": "Done."}

        runner = MagicMock()
        runner.run = fake_run
        return runner

    with patch("lib.capture_pipeline.build_runner", side_effect=fake_build_runner):
        from lib.capture_pipeline import run_capture
        request = CaptureRequest(client_id="client-1", text="Notes")
        result = await run_capture(request, user_id="user-1")

    assert result.memories_written == 2
    assert len(result.proposed_actions) == 1
    assert result.proposed_actions[0].action_type == "create_task"
    assert result.proposed_actions[0].priority == "high"
