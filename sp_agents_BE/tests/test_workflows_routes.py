"""Integration tests for /workflows routes."""
import json
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from api.main import app

HEADERS = {"Authorization": "Bearer test-token"}


@pytest.mark.asyncio
async def test_list_workflows() -> None:
    fake_rows = [{"id": "wf-1", "name": "Pipeline", "slug": "pipeline"}]
    with patch("api.routes.workflows.WorkflowRepo") as MockRepo:
        MockRepo.return_value.list_for_user = AsyncMock(return_value=fake_rows)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/workflows", headers=HEADERS)
    assert response.status_code == 200
    assert response.json()[0]["id"] == "wf-1"


@pytest.mark.asyncio
async def test_create_workflow_returns_201() -> None:
    payload = {
        "name": "Pipeline",
        "description": "Test",
        "slug": "pipeline",
        "enabled": True,
    }
    with patch("api.routes.workflows.WorkflowRepo") as MockRepo:
        MockRepo.return_value.create = AsyncMock(return_value={"id": "wf-1", **payload})
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/workflows", headers=HEADERS, json=payload)
    assert response.status_code == 201
    assert response.json()["slug"] == "pipeline"


@pytest.mark.asyncio
async def test_execute_workflow_streams_sse() -> None:
    workflow_row = {
        "id": "wf-1",
        "name": "Pipeline",
        "enabled": True,
        "definition": {
            "nodes": [
                {"id": "input-1", "type": "input", "position": {"x": 0, "y": 0}},
                {
                    "id": "node-a",
                    "type": "sub_agent",
                    "sub_agent_id": "canva",
                    "role": "Do it",
                    "position": {"x": 100, "y": 0},
                },
            ],
            "edges": [{"id": "e1", "source": "input-1", "target": "node-a"}],
        },
    }

    async def fake_stream(_input: str):
        yield {"type": "node_start", "node_id": "node-a", "sub_agent_id": "canva"}
        yield {"type": "node_complete", "node_id": "node-a", "sub_agent_id": "canva", "output": "done"}
        yield {"type": "done", "output": "done", "steps": []}

    with patch("api.routes.workflows.WorkflowRepo") as MockRepo, patch(
        "api.routes.workflows.WorkflowRunner"
    ) as MockRunner, patch("api.routes.workflows.AgentRepo") as MockAgentRepo:
        MockRepo.return_value.get = AsyncMock(return_value=workflow_row)
        MockAgentRepo.return_value.list_agents = AsyncMock(return_value=[])
        instance = MockRunner.return_value
        instance.stream = fake_stream

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/workflows/wf-1/execute",
                headers=HEADERS,
                json={"input": "hello"},
            )

    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    lines = [line for line in response.text.split("\n") if line.startswith("data:")]
    events = [json.loads(line.removeprefix("data:").strip()) for line in lines]
    assert events[0]["type"] == "node_start"
    assert events[-1]["type"] == "done"
