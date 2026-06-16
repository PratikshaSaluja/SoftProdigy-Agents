"""Route integration tests for POST /capture — pipeline is mocked."""
import pytest
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient, ASGITransport

from lib.client_models import CaptureResponse, ProposedAction
from api.main import app


@pytest.mark.asyncio
async def test_capture_text_returns_200():
    mock_response = CaptureResponse(
        transcript="Meeting notes",
        summary="Client discussed Q2 goals.",
        memories_written=3,
        proposed_actions=[
            ProposedAction(action_type="create_task", description="Update Asana board")
        ],
    )
    with patch("api.routes.capture.run_capture", new_callable=AsyncMock) as mock_capture:
        mock_capture.return_value = mock_response
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            resp = await ac.post(
                "/capture",
                json={
                    "client_id": "client-1",
                    "text": "Meeting notes",
                },
                headers={"Authorization": "Bearer test-token"},
            )

    assert resp.status_code == 200
    data = resp.json()
    assert data["summary"] == "Client discussed Q2 goals."
    assert data["memories_written"] == 3
    assert len(data["proposed_actions"]) == 1
    assert data["proposed_actions"][0]["action_type"] == "create_task"


@pytest.mark.asyncio
async def test_capture_access_denied_returns_403():
    with patch("api.routes.capture.run_capture", new_callable=AsyncMock) as mock_capture:
        mock_capture.side_effect = PermissionError("Access denied to client client-1")
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            resp = await ac.post(
                "/capture",
                json={
                    "client_id": "client-1",
                    "text": "Notes",
                },
                headers={"Authorization": "Bearer test-token"},
            )

    assert resp.status_code == 403
    assert "Access denied" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_capture_no_input_returns_400():
    with patch("api.routes.capture.run_capture", new_callable=AsyncMock) as mock_capture:
        mock_capture.side_effect = ValueError("Must provide text, loom_url, or audio_base64")
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            resp = await ac.post(
                "/capture",
                json={"client_id": "client-1"},
                headers={"Authorization": "Bearer test-token"},
            )

    assert resp.status_code == 400
    assert "Must provide" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_capture_loom_url_accepted():
    mock_response = CaptureResponse(
        transcript="Loom transcript",
        summary="Summary",
        memories_written=1,
        proposed_actions=[],
    )
    with patch("api.routes.capture.run_capture", new_callable=AsyncMock) as mock_capture:
        mock_capture.return_value = mock_response
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            resp = await ac.post(
                "/capture",
                json={
                    "client_id": "client-1",
                    "loom_url": "https://www.loom.com/share/abc123",
                },
                headers={"Authorization": "Bearer test-token"},
            )

    assert resp.status_code == 200
    assert resp.json()["transcript"] == "Loom transcript"
