"""Tests for capture-related Pydantic models."""
import pytest
from lib.client_models import CaptureRequest, CaptureResponse, ProposedAction


def test_proposed_action_defaults():
    action = ProposedAction(action_type="create_task", description="Follow up with client")
    assert action.priority == "medium"


def test_proposed_action_high_priority():
    action = ProposedAction(action_type="schedule_call", description="Urgent meeting", priority="high")
    assert action.priority == "high"


def test_capture_request_text_only():
    req = CaptureRequest(client_id="client-1", text="Meeting notes here")
    assert req.text == "Meeting notes here"
    assert req.loom_url is None
    assert req.audio_base64 is None
    assert req.source == "manual"


def test_capture_request_loom():
    req = CaptureRequest(client_id="client-1", loom_url="https://www.loom.com/share/abc123")
    assert req.loom_url == "https://www.loom.com/share/abc123"


def test_capture_request_audio():
    req = CaptureRequest(
        client_id="client-1",
        audio_base64="dGVzdA==",
        audio_filename="meeting.mp3",
    )
    assert req.audio_filename == "meeting.mp3"


def test_capture_response():
    resp = CaptureResponse(
        transcript="Raw transcript text",
        summary="Client discussed Q2 goals",
        memories_written=3,
        proposed_actions=[
            ProposedAction(action_type="create_task", description="Update Asana board")
        ],
    )
    assert resp.memories_written == 3
    assert len(resp.proposed_actions) == 1
