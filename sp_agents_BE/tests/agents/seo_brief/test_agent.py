import pytest
from unittest.mock import AsyncMock, patch

from agents.seo_brief.agent import run, stream
from agents.seo_brief.schema import SEOBrief, SEOBriefRequest

VALID_RESULT = {
    "title": "Best Personal Injury Lawyer",
    "meta_description": "Find the best personal injury lawyer near you.",
    "target_keyword": "personal injury lawyer",
    "cluster_keywords": ["injury attorney", "accident lawyer"],
    "h1": "Top Personal Injury Lawyers",
    "h2_headings": ["What is a Personal Injury Lawyer?", "How to Choose"],
    "internal_link_suggestions": ["/about", "/contact"],
    "word_count_target": 1500,
    "brief_outline": "This article covers personal injury law. It explains how to find a lawyer. It discusses fees.",
    "confidence_score": 0.9,
    "asana_task_id": "12345",
}


async def test_run_returns_seo_brief():
    request = SEOBriefRequest(
        keyword_cluster=["personal injury lawyer"],
        geo="us",
        competitors=["example.com"],
    )
    with patch("agents.seo_brief.agent._runner") as mock_runner:
        mock_runner.run = AsyncMock(return_value=VALID_RESULT)
        result = await run(request)
    assert isinstance(result, SEOBrief)
    assert result.target_keyword == "personal injury lawyer"
    assert result.asana_task_id == "12345"


async def test_run_passes_client_id_to_runner():
    request = SEOBriefRequest(
        keyword_cluster=["kw"],
        competitors=["example.com"],
        client_id="lawyers_corner",
    )
    with patch("agents.seo_brief.agent._runner") as mock_runner:
        mock_runner.run = AsyncMock(return_value=VALID_RESULT)
        await run(request)
    # run(user_message, client_id) — client_id is second positional arg
    assert mock_runner.run.call_args[0][1] == "lawyers_corner"


async def test_run_propagates_value_error_from_runner():
    request = SEOBriefRequest(
        keyword_cluster=["kw"],
        competitors=["example.com"],
    )
    with patch("agents.seo_brief.agent._runner") as mock_runner:
        mock_runner.run = AsyncMock(side_effect=ValueError("bad JSON"))
        with pytest.raises(ValueError, match="bad JSON"):
            await run(request)


async def test_stream_yields_runner_events():
    request = SEOBriefRequest(
        keyword_cluster=["personal injury lawyer"],
        geo="us",
        competitors=["example.com"],
    )

    async def fake_runner_stream(user_message, client_id):
        yield {"type": "step", "label": "Fetching keyword data from SEMrush..."}
        yield {"type": "result", "data": VALID_RESULT}

    with patch("agents.seo_brief.agent._runner") as mock_runner:
        mock_runner.stream = fake_runner_stream
        events = [e async for e in stream(request)]

    assert len(events) == 2
    assert events[0] == {"type": "step", "label": "Fetching keyword data from SEMrush..."}
    assert events[1]["type"] == "result"
    assert events[1]["data"]["title"] == "Best Personal Injury Lawyer"


async def test_stream_passes_client_id():
    request = SEOBriefRequest(
        keyword_cluster=["kw"],
        competitors=["example.com"],
        client_id="lawyers_corner",
    )
    captured: dict = {}

    async def fake_runner_stream(user_message, client_id):
        captured["client_id"] = client_id
        yield {"type": "step", "label": "Fetching keyword data from SEMrush..."}

    with patch("agents.seo_brief.agent._runner") as mock_runner:
        mock_runner.stream = fake_runner_stream
        async for _ in stream(request):
            pass

    assert captured["client_id"] == "lawyers_corner"
