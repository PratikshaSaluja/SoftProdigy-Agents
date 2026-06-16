import json
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)

VALID_REQUEST = {
    "keyword_cluster": ["personal injury lawyer"],
    "geo": "us",
    "competitors": ["example.com"],
}

VALID_RESULT_DATA = {
    "title": "Best Personal Injury Lawyer",
    "meta_description": "Find the best personal injury lawyer near you.",
    "target_keyword": "personal injury lawyer",
    "cluster_keywords": ["injury attorney"],
    "h1": "Top Personal Injury Lawyers",
    "h2_headings": ["How to Choose"],
    "internal_link_suggestions": ["/contact"],
    "word_count_target": 1500,
    "brief_outline": "This covers injury law. It explains the process. It discusses costs.",
    "confidence_score": 0.9,
    "asana_task_id": "12345",
}


def _parse_sse_events(lines) -> list[dict]:
    """Parse 'data: {...}' lines into a list of dicts."""
    events = []
    for line in lines:
        line = line.strip()
        if line.startswith("data: "):
            events.append(json.loads(line[6:]))
    return events


async def _fake_stream_step_and_result(request):
    yield {"type": "step", "label": "Fetching keyword data from SEMrush..."}
    yield {"type": "step", "label": "Expanding keyword cluster..."}
    yield {"type": "result", "data": VALID_RESULT_DATA}


async def _fake_stream_error(request):
    yield {"type": "error", "message": "SEMrush API returned 429"}


def test_stream_yields_step_result_and_done_events(monkeypatch):
    import api.routes.seo_brief as route_module
    monkeypatch.setattr(route_module.agent, "stream", _fake_stream_step_and_result)

    with client.stream("POST", "/seo-brief", json=VALID_REQUEST) as response:
        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        events = _parse_sse_events(response.iter_lines())

    assert len(events) == 4  # 2 steps + 1 result + 1 done
    assert events[0] == {"type": "step", "label": "Fetching keyword data from SEMrush..."}
    assert events[1] == {"type": "step", "label": "Expanding keyword cluster..."}
    assert events[2]["type"] == "result"
    assert events[2]["data"]["title"] == "Best Personal Injury Lawyer"
    assert events[-1] == {"type": "done"}


def test_stream_missing_required_fields_returns_422():
    response = client.post("/seo-brief", json={"geo": "us"})
    assert response.status_code == 422


def test_stream_yields_error_event_on_upstream_failure(monkeypatch):
    import api.routes.seo_brief as route_module
    monkeypatch.setattr(route_module.agent, "stream", _fake_stream_error)

    with client.stream("POST", "/seo-brief", json=VALID_REQUEST) as response:
        assert response.status_code == 200
        events = _parse_sse_events(response.iter_lines())

    assert len(events) == 2  # 1 error + 1 done
    assert events[0] == {"type": "error", "message": "SEMrush API returned 429"}
    assert events[1] == {"type": "done"}
