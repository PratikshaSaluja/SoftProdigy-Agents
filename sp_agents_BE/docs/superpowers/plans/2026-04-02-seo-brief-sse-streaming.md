# SEO Brief SSE Streaming Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the blocking `POST /seo-brief` JSON endpoint with a Server-Sent Events stream that emits real-time step labels as the LangGraph agent calls tools, then delivers the final result.

**Architecture:** `AgentRunner.stream()` wraps `astream_events(version="v2")` and yields typed dicts; `agent.stream()` forwards those dicts; the FastAPI route wraps them in SSE `data:` lines via `StreamingResponse`. The frontend uses `fetch()` + `ReadableStream` (not `EventSource`) to consume the POST-based SSE stream and updates Angular signals for live step display.

**Tech Stack:** Python 3.11, FastAPI `StreamingResponse`, LangGraph `astream_events`, TypeScript, Angular 21 signals, `fetch()` ReadableStream, Vitest (globals enabled via `tsconfig.spec.json`)

---

## File Map

**Backend — modify:**
- `lib/runner.py` — add `stream()` async generator + `_tool_label()` static method
- `agents/seo_brief/agent.py` — add `stream()` async generator
- `api/routes/seo_brief.py` — **replace entirely** with SSE `StreamingResponse` handler
- `tests/lib/test_runner.py` — add `TestToolLabel` + `TestAgentRunnerStream` classes
- `tests/agents/seo_brief/test_agent.py` — add `test_stream_yields_runner_events` + `test_stream_passes_client_id`
- `tests/api/test_seo_brief_route.py` — **replace entirely** (old tests assumed JSON response + exception handlers; both are gone)

**Frontend — modify/create:**
- `src/app/core/api/seo-brief.models.ts` — append SSE event union types
- `src/app/core/api/seo-brief.service.ts` — add `createBriefStream()` (keep `createBrief()`)
- `src/app/core/api/seo-brief.service.spec.ts` — **new file**, Vitest tests for `createBriefStream()`
- `src/app/domains/admin/modules/agents/features/seo-brief-agent.ts` — add `steps`/`currentStep` signals, switch to `createBriefStream()`, update template

---

### Task 1: AgentRunner.stream() + _tool_label() + runner tests

**Files:**
- Modify: `lib/runner.py`
- Modify: `tests/lib/test_runner.py`

- [ ] **Step 1: Write the failing tests**

Add two new test classes at the bottom of `tests/lib/test_runner.py`. The full file after edits:

```python
import pytest
from unittest.mock import MagicMock
from langchain_core.messages import AIMessage, HumanMessage

from lib.runner import AgentRunner


class TestParseJson:
    def test_plain_json(self):
        assert AgentRunner._parse_json('{"key": "value"}') == {"key": "value"}

    def test_json_with_backtick_json_fence(self):
        text = '```json\n{"key": "value"}\n```'
        assert AgentRunner._parse_json(text) == {"key": "value"}

    def test_json_with_plain_fence(self):
        text = '```\n{"key": "value"}\n```'
        assert AgentRunner._parse_json(text) == {"key": "value"}

    def test_whitespace_stripped(self):
        assert AgentRunner._parse_json('  {"key": 1}  ') == {"key": 1}

    def test_invalid_json_raises_value_error(self):
        with pytest.raises(ValueError, match="valid JSON"):
            AgentRunner._parse_json("not valid json")

    def test_prose_prefix_with_fenced_json(self):
        text = "Here is the result:\n```json\n{\"key\": \"value\"}\n```"
        assert AgentRunner._parse_json(text) == {"key": "value"}

    def test_fence_with_trailing_content_after_closing(self):
        text = "```json\n{\"key\": \"value\"}\n```\nSome trailing note."
        assert AgentRunner._parse_json(text) == {"key": "value"}


class TestExtractLastText:
    def test_string_content(self):
        messages = [HumanMessage(content="hi"), AIMessage(content="response")]
        assert AgentRunner._extract_last_text(messages) == "response"

    def test_list_content_extracts_text_blocks_only(self):
        messages = [
            AIMessage(content=[
                {"type": "text", "text": "hello"},
                {"type": "tool_use", "id": "x", "name": "some_tool"},
            ])
        ]
        assert AgentRunner._extract_last_text(messages) == "hello"

    def test_returns_last_ai_message_not_first(self):
        messages = [
            AIMessage(content="first"),
            HumanMessage(content="user turn"),
            AIMessage(content="last"),
        ]
        assert AgentRunner._extract_last_text(messages) == "last"

    def test_no_ai_message_returns_empty_string(self):
        assert AgentRunner._extract_last_text([HumanMessage(content="hi")]) == ""


class TestMakeConfig:
    def test_run_name(self):
        config = AgentRunner._make_config("seo_brief_agent", "client_abc")
        assert config["run_name"] == "seo_brief_agent"

    def test_tags_contain_agent_name_and_client(self):
        config = AgentRunner._make_config("seo_brief_agent", "client_abc")
        assert "seo_brief_agent" in config["tags"]
        assert "client:client_abc" in config["tags"]

    def test_metadata_fields(self):
        config = AgentRunner._make_config("seo_brief_agent", "client_abc")
        assert config["metadata"]["agent"] == "seo_brief_agent"
        assert config["metadata"]["client_id"] == "client_abc"


class TestToolLabel:
    def test_get_keyword_overview(self):
        assert AgentRunner._tool_label("get_keyword_overview") == "Fetching keyword data from SEMrush..."

    def test_get_related_keywords(self):
        assert AgentRunner._tool_label("get_related_keywords") == "Expanding keyword cluster..."

    def test_create_asana_task(self):
        assert AgentRunner._tool_label("create_asana_task") == "Creating Asana task..."

    def test_unknown_tool_falls_back(self):
        assert AgentRunner._tool_label("my_custom_tool") == "Running my_custom_tool..."


class TestAgentRunnerStream:
    async def test_yields_step_event_on_tool_start(self):
        runner = object.__new__(AgentRunner)
        runner.agent_name = "test_agent"

        async def fake_astream(input, config, version):
            yield {"event": "on_tool_start", "name": "get_keyword_overview"}

        runner.graph = MagicMock()
        runner.graph.astream_events = fake_astream

        events = [e async for e in runner.stream("hello")]
        assert events == [{"type": "step", "label": "Fetching keyword data from SEMrush..."}]

    async def test_yields_result_event_on_chain_end_with_valid_json(self):
        runner = object.__new__(AgentRunner)
        runner.agent_name = "test_agent"

        async def fake_astream(input, config, version):
            yield {
                "event": "on_chain_end",
                "data": {
                    "output": {
                        "messages": [AIMessage(content='{"title": "Test Title"}')]
                    }
                },
            }

        runner.graph = MagicMock()
        runner.graph.astream_events = fake_astream

        events = [e async for e in runner.stream("hello")]
        assert events == [{"type": "result", "data": {"title": "Test Title"}}]

    async def test_skips_chain_end_with_non_json_message(self):
        runner = object.__new__(AgentRunner)
        runner.agent_name = "test_agent"

        async def fake_astream(input, config, version):
            yield {
                "event": "on_chain_end",
                "data": {
                    "output": {
                        "messages": [AIMessage(content="Thinking about it...")]
                    }
                },
            }

        runner.graph = MagicMock()
        runner.graph.astream_events = fake_astream

        events = [e async for e in runner.stream("hello")]
        assert events == []

    async def test_yields_error_event_on_exception(self):
        runner = object.__new__(AgentRunner)
        runner.agent_name = "test_agent"

        async def fake_astream(input, config, version):
            raise RuntimeError("API timeout")
            yield  # pragma: no cover — makes this an async generator

        runner.graph = MagicMock()
        runner.graph.astream_events = fake_astream

        events = [e async for e in runner.stream("hello")]
        assert events == [{"type": "error", "message": "API timeout"}]

    async def test_passes_client_id_in_config_tags(self):
        runner = object.__new__(AgentRunner)
        runner.agent_name = "test_agent"
        captured_config: dict = {}

        async def fake_astream(input, config, version):
            captured_config.update(config)
            return
            yield  # pragma: no cover

        runner.graph = MagicMock()
        runner.graph.astream_events = fake_astream

        async for _ in runner.stream("hello", client_id="client_xyz"):
            pass

        assert "client:client_xyz" in captured_config.get("tags", [])
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_BE"
pytest tests/lib/test_runner.py::TestToolLabel tests/lib/test_runner.py::TestAgentRunnerStream -v
```

Expected: `ERROR` or `FAILED` — `_tool_label` and `stream` don't exist yet.

- [ ] **Step 3: Add stream() and _tool_label() to lib/runner.py**

The full updated `lib/runner.py`:

```python
"""
AgentRunner — generic LangGraph ReAct agent runner.
Reusable base for all Atlas OS agents. No domain knowledge here.
"""
import json
import os
import re
from typing import Any, AsyncGenerator

from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from langgraph.prebuilt import create_react_agent

load_dotenv()

DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "claude-opus-4-6")


class AgentRunner:
    def __init__(
        self,
        agent_name: str,
        system_prompt: str,
        tools: list[BaseTool],
        model: str = DEFAULT_MODEL,
        max_tokens: int = 4096,
    ):
        self.agent_name = agent_name
        # ChatAnthropic validates ANTHROPIC_API_KEY at instantiation.
        # tests/conftest.py sets a dummy key so this doesn't fail during test collection.
        llm = ChatAnthropic(
            model=model,
            max_tokens=max_tokens,
            api_key=os.getenv("ANTHROPIC_API_KEY"),
        )
        self.graph = create_react_agent(model=llm, tools=tools, prompt=system_prompt)

    async def run(self, user_message: str, client_id: str = "default") -> Any:
        config = self._make_config(self.agent_name, client_id)
        result = await self.graph.ainvoke(
            {"messages": [{"role": "user", "content": user_message}]},
            config=config,
        )
        text = self._extract_last_text(result["messages"])
        return self._parse_json(text)

    async def stream(
        self, user_message: str, client_id: str = "default"
    ) -> AsyncGenerator[dict, None]:
        """
        Async generator that yields dicts:
          {"type": "step",   "label": str}
          {"type": "result", "data": dict}
          {"type": "error",  "message": str}
        Caller is responsible for emitting "done".
        """
        config = self._make_config(self.agent_name, client_id)
        try:
            async for event in self.graph.astream_events(
                {"messages": [{"role": "user", "content": user_message}]},
                config=config,
                version="v2",
            ):
                kind = event.get("event")
                if kind == "on_tool_start":
                    tool_name = event.get("name", "")
                    yield {"type": "step", "label": self._tool_label(tool_name)}
                elif kind == "on_chain_end":
                    messages = (
                        event.get("data", {}).get("output", {}).get("messages", [])
                    )
                    if messages:
                        text = self._extract_last_text(messages)
                        if text:
                            try:
                                parsed = self._parse_json(text)
                                yield {"type": "result", "data": parsed}
                            except ValueError:
                                pass  # intermediate chain end — not the final JSON output
        except Exception as exc:
            yield {"type": "error", "message": str(exc)}

    @staticmethod
    def _tool_label(tool_name: str) -> str:
        labels = {
            "get_keyword_overview": "Fetching keyword data from SEMrush...",
            "get_related_keywords": "Expanding keyword cluster...",
            "create_asana_task":    "Creating Asana task...",
        }
        return labels.get(tool_name, f"Running {tool_name}...")

    @staticmethod
    def _make_config(agent_name: str, client_id: str) -> RunnableConfig:
        # No thread_id — each ainvoke starts a fresh stateless graph.
        # If you add thread_id for memory, be aware that concurrent
        # requests with the same thread_id will share state.
        return RunnableConfig(
            run_name=agent_name,
            tags=[agent_name, f"client:{client_id}"],
            metadata={"agent": agent_name, "client_id": client_id},
        )

    @staticmethod
    def _extract_last_text(messages: list) -> str:
        for msg in reversed(messages):
            if isinstance(msg, AIMessage):
                content = msg.content
                if isinstance(content, list):
                    return "\n".join(
                        b["text"]
                        for b in content
                        if isinstance(b, dict) and b.get("type") == "text"
                    )
                return str(content)
        return ""

    @staticmethod
    def _parse_json(text: str) -> Any:
        text = text.strip()
        # Extract fenced JSON block from anywhere in the text
        fence_match = re.search(r"```(?:json)?\n([\s\S]*?)```", text)
        if fence_match:
            text = fence_match.group(1).strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Agent did not return valid JSON: {exc}\n\nRaw output:\n{text}"
            ) from exc
```

- [ ] **Step 4: Run all runner tests to verify they pass**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_BE"
pytest tests/lib/test_runner.py -v
```

Expected: all tests PASS (existing 14 + new 9 = 23 total).

- [ ] **Step 5: Commit**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_BE"
git add lib/runner.py tests/lib/test_runner.py
git commit -m "feat: add AgentRunner.stream() and _tool_label() with tests"
```

---

### Task 2: agent.stream() + agent tests

**Files:**
- Modify: `agents/seo_brief/agent.py`
- Modify: `tests/agents/seo_brief/test_agent.py`

- [ ] **Step 1: Write the failing tests**

Append these two tests to `tests/agents/seo_brief/test_agent.py`. The full file after edits:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_BE"
pytest tests/agents/seo_brief/test_agent.py::test_stream_yields_runner_events tests/agents/seo_brief/test_agent.py::test_stream_passes_client_id -v
```

Expected: `ImportError` — `stream` not exported from `agents.seo_brief.agent` yet.

- [ ] **Step 3: Add stream() to agents/seo_brief/agent.py**

The full updated `agents/seo_brief/agent.py`:

```python
"""
SEO Brief Agent — LangGraph implementation.
Input:  SEOBriefRequest (keyword_cluster, geo, competitors, client_id)
Output: SEOBrief — validated Pydantic model, Asana task created.
"""
import json
from typing import AsyncGenerator

from agents.seo_brief.schema import SEOBrief, SEOBriefRequest
from agents.seo_brief.tools import TOOLS
from lib.runner import AgentRunner

AGENT_NAME = "seo_brief_agent"

SYSTEM_PROMPT = """You are an expert SEO content strategist for a digital marketing agency.

Your job is to produce a structured SEO content brief given:
- A keyword cluster (primary + supporting keywords)
- A target geography / market
- Competitor domains to benchmark against

## Steps
1. Call get_keyword_overview for all provided keywords to get volume, difficulty, and CPC.
2. Call get_related_keywords on the top primary keyword to expand the cluster.
3. Select the best primary keyword based on volume-to-difficulty ratio.
4. Draft the brief: title, meta description, H1, H2 headings, internal link suggestions,
   recommended word count, and a 3–5 sentence outline.
5. Call create_asana_task — name = article title, notes = full brief summary.
6. Return ONLY a single valid JSON object. No prose before or after it.

## Output schema
{
  "title": "string",
  "meta_description": "string (120–160 chars)",
  "target_keyword": "string",
  "cluster_keywords": ["string"],
  "h1": "string",
  "h2_headings": ["string"],
  "internal_link_suggestions": ["string"],
  "word_count_target": integer,
  "brief_outline": "string (3–5 sentences)",
  "confidence_score": float (0.0–1.0),
  "asana_task_id": "string"
}

## Rules
- JSON only. No markdown fences. No explanation text outside the JSON object.
- confidence_score: 1.0 = strong keyword data, 0.5 = thin data, 0.0 = no data.
- word_count_target: based on niche depth and competitor content length estimates.
"""

_runner = AgentRunner(
    agent_name=AGENT_NAME,
    system_prompt=SYSTEM_PROMPT,
    tools=TOOLS,
)

# LangGraph Studio / `langgraph dev` — must be a compiled graph (see langgraph.json).
graph = _runner.graph


async def run(request: SEOBriefRequest) -> SEOBrief:
    user_message = (
        f"Keyword cluster: {json.dumps(request.keyword_cluster)}\n"
        f"Target geography: {request.geo}\n"
        f"Competitor domains: {json.dumps(request.competitors)}"
    )
    result = await _runner.run(user_message, request.client_id)
    return SEOBrief(**result)


async def stream(request: SEOBriefRequest) -> AsyncGenerator[dict, None]:
    user_message = (
        f"Keyword cluster: {json.dumps(request.keyword_cluster)}\n"
        f"Target geography: {request.geo}\n"
        f"Competitor domains: {json.dumps(request.competitors)}"
    )
    async for event in _runner.stream(user_message, request.client_id):
        yield event
```

- [ ] **Step 4: Run all agent tests to verify they pass**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_BE"
pytest tests/agents/seo_brief/test_agent.py -v
```

Expected: all 5 tests PASS.

- [ ] **Step 5: Commit**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_BE"
git add agents/seo_brief/agent.py tests/agents/seo_brief/test_agent.py
git commit -m "feat: add seo_brief agent.stream() with tests"
```

---

### Task 3: Replace route with SSE StreamingResponse + replace route tests

**Files:**
- Replace: `api/routes/seo_brief.py`
- Replace: `tests/api/test_seo_brief_route.py`

**Context:** The existing route tests (`test_post_seo_brief_success`, `test_post_seo_brief_agent_parse_failure_returns_500`, `test_post_seo_brief_upstream_api_failure_returns_502`) all test `agent.run` with exception handlers. After the route change, there are no exception handlers — errors become `{"type":"error"}` SSE events yielded by `agent.stream`. All 4 old tests are replaced.

- [ ] **Step 1: Write the new route tests (replacing the old file)**

Write the full replacement for `tests/api/test_seo_brief_route.py`:

```python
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
        events = _parse_sse_events(response.iter_lines())

    assert events[0] == {"type": "error", "message": "SEMrush API returned 429"}
    assert events[-1] == {"type": "done"}
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_BE"
pytest tests/api/test_seo_brief_route.py -v
```

Expected: tests fail — route still returns JSON, not SSE.

- [ ] **Step 3: Replace api/routes/seo_brief.py**

Write the full replacement for `api/routes/seo_brief.py`:

```python
import json as _json
from typing import AsyncGenerator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

import agents.seo_brief.agent as agent
from agents.seo_brief.schema import SEOBriefRequest

router = APIRouter()


async def _event_generator(request: SEOBriefRequest) -> AsyncGenerator[str, None]:
    async for event in agent.stream(request):
        yield f"data: {_json.dumps(event)}\n\n"
    yield f"data: {_json.dumps({'type': 'done'})}\n\n"


@router.post("/seo-brief")
async def create_seo_brief(request: SEOBriefRequest) -> StreamingResponse:
    return StreamingResponse(
        _event_generator(request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
```

- [ ] **Step 4: Run all route tests to verify they pass**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_BE"
pytest tests/api/test_seo_brief_route.py -v
```

Expected: all 3 tests PASS.

- [ ] **Step 5: Run the full test suite to confirm no regressions**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_BE"
pytest -v
```

Expected: all tests PASS. The 3 old route tests are gone; 3 new ones replace them. Total count increases by 9 (runner) + 2 (agent) − 1 (net route) = +10 from baseline of 39.

- [ ] **Step 6: Commit**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_BE"
git add api/routes/seo_brief.py tests/api/test_seo_brief_route.py
git commit -m "feat: replace POST /seo-brief with SSE StreamingResponse"
```

---

### Task 4: FE SSE types + createBriefStream() + service spec

**Files:**
- Modify: `src/app/core/api/seo-brief.models.ts`
- Modify: `src/app/core/api/seo-brief.service.ts`
- Create: `src/app/core/api/seo-brief.service.spec.ts`

**Context:** The FE project root is `/Users/user/Projects/Atlas OS/AtlasOS_FE/atlas-web`. Run tests with `ng test atlas-web`. `tsconfig.spec.json` sets `"types": ["vitest/globals"]` — `describe`, `it`, `expect`, `vi`, `beforeEach` are all globals, no imports needed.

- [ ] **Step 1: Write the failing service spec**

Create `src/app/core/api/seo-brief.service.spec.ts`:

```typescript
import { TestBed } from '@angular/core/testing';
import { SeoBriefService } from './seo-brief.service';
import type { SseEvent } from './seo-brief.models';

function makeReadableStream(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
      }
      controller.close();
    },
  });
}

describe('SeoBriefService.createBriefStream', () => {
  let service: SeoBriefService;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    service = TestBed.inject(SeoBriefService);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('emits step, result, and done events from a single-chunk SSE stream', async () => {
    const chunk =
      'data: {"type":"step","label":"Fetching keyword data from SEMrush..."}\n\n' +
      'data: {"type":"result","data":{"title":"Test"}}\n\n' +
      'data: {"type":"done"}\n\n';

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, body: makeReadableStream([chunk]) }),
    );

    const events: SseEvent[] = await new Promise((resolve, reject) => {
      const collected: SseEvent[] = [];
      service
        .createBriefStream({ keyword_cluster: ['kw'], geo: 'us', competitors: ['ex.com'] })
        .subscribe({ next: (e) => collected.push(e), complete: () => resolve(collected), error: reject });
    });

    expect(events[0]).toEqual({ type: 'step', label: 'Fetching keyword data from SEMrush...' });
    expect(events[1]).toEqual({ type: 'result', data: { title: 'Test' } });
    expect(events[2]).toEqual({ type: 'done' });
  });

  it('handles events split across multiple stream chunks', async () => {
    const part1 = 'data: {"type":"step","label":"Fetch';
    const part2 = 'ing keyword data from SEMrush..."}\n\n';

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, body: makeReadableStream([part1, part2]) }),
    );

    const events: SseEvent[] = await new Promise((resolve, reject) => {
      const collected: SseEvent[] = [];
      service
        .createBriefStream({ keyword_cluster: ['kw'], geo: 'us', competitors: ['ex.com'] })
        .subscribe({ next: (e) => collected.push(e), complete: () => resolve(collected), error: reject });
    });

    expect(events[0]).toEqual({ type: 'step', label: 'Fetching keyword data from SEMrush...' });
  });

  it('errors the observable when fetch returns a non-ok response', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: false, status: 422, body: null }),
    );

    const errorMessage: string = await new Promise((resolve) => {
      service
        .createBriefStream({ keyword_cluster: ['kw'], geo: 'us', competitors: ['ex.com'] })
        .subscribe({ error: (e: Error) => resolve(e.message) });
    });

    expect(errorMessage).toContain('422');
  });

  it('sends the request body with client_id defaulting to "default"', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, body: makeReadableStream(['']) }),
    );

    await new Promise<void>((resolve) => {
      service
        .createBriefStream({ keyword_cluster: ['kw'], geo: 'us', competitors: ['ex.com'] })
        .subscribe({ complete: resolve, error: resolve });
    });

    const fetchArgs = (fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    const body = JSON.parse(fetchArgs[1].body as string);
    expect(body.client_id).toBe('default');
    expect(body.keyword_cluster).toEqual(['kw']);
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_FE/atlas-web"
ng test atlas-web --include="src/app/core/api/seo-brief.service.spec.ts"
```

Expected: compile error — `createBriefStream` does not exist on `SeoBriefService` and `SseEvent` is not exported from models.

- [ ] **Step 3: Add SSE event types to seo-brief.models.ts**

The full updated `src/app/core/api/seo-brief.models.ts`:

```typescript
export type SeoBriefRequestDto = {
  keyword_cluster: string[];
  geo: string;
  competitors: string[];
  client_id?: string;
};

export type SeoBriefResponseDto = {
  title: string;
  meta_description: string;
  target_keyword: string;
  cluster_keywords: string[];
  h1: string;
  h2_headings: string[];
  internal_link_suggestions: string[];
  word_count_target: number;
  brief_outline: string;
  confidence_score: number;
  asana_task_id: string;
};

export type SseStepEvent   = { type: 'step';   label: string };
export type SseResultEvent = { type: 'result'; data: SeoBriefResponseDto };
export type SseErrorEvent  = { type: 'error';  message: string };
export type SseDoneEvent   = { type: 'done' };

export type SseEvent =
  | SseStepEvent
  | SseResultEvent
  | SseErrorEvent
  | SseDoneEvent;
```

- [ ] **Step 4: Add createBriefStream() to seo-brief.service.ts**

The full updated `src/app/core/api/seo-brief.service.ts`:

```typescript
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { catchError, Observable, throwError } from 'rxjs';
import { environment } from '@/environments/environment';
import {
  SeoBriefRequestDto,
  SeoBriefResponseDto,
  SseEvent,
} from '@/app/core/api/seo-brief.models';

@Injectable({ providedIn: 'root' })
export class SeoBriefService {
  private http = inject(HttpClient);

  createBrief(body: SeoBriefRequestDto): Observable<SeoBriefResponseDto> {
    const base = environment.apiBaseUrl.replace(/\/$/, '');
    const url = `${base}/seo-brief`;
    return this.http
      .post<SeoBriefResponseDto>(url, {
        ...body,
        client_id: body.client_id ?? 'default',
      })
      .pipe(catchError((err) => throwError(() => this.mapError(err))));
  }

  createBriefStream(body: SeoBriefRequestDto): Observable<SseEvent> {
    const url = `${environment.apiBaseUrl.replace(/\/$/, '')}/seo-brief`;
    return new Observable<SseEvent>((observer) => {
      const controller = new AbortController();

      fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...body, client_id: body.client_id ?? 'default' }),
        signal: controller.signal,
      })
        .then(async (res) => {
          if (!res.ok || !res.body) {
            observer.error(new Error(`Request failed (${res.status})`));
            return;
          }
          const reader = res.body.getReader();
          const decoder = new TextDecoder();
          let buffer = '';

          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const parts = buffer.split('\n\n');
            buffer = parts.pop() ?? '';
            for (const part of parts) {
              const data = part.replace(/^data: /, '').trim();
              if (!data) continue;
              try {
                observer.next(JSON.parse(data) as SseEvent);
              } catch {
                // malformed line — skip
              }
            }
          }
          observer.complete();
        })
        .catch((err: unknown) => {
          if (err instanceof Error && err.name !== 'AbortError') {
            observer.error(err);
          }
        });

      return () => controller.abort();
    });
  }

  private mapError(err: unknown): Error {
    if (err instanceof HttpErrorResponse) {
      const detail = (err.error as { detail?: string })?.detail;
      if (typeof detail === 'string') {
        return new Error(detail);
      }
      return new Error(err.message || `Request failed (${err.status})`);
    }
    return err instanceof Error ? err : new Error('Request failed');
  }
}
```

- [ ] **Step 5: Run service spec to verify tests pass**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_FE/atlas-web"
ng test atlas-web --include="src/app/core/api/seo-brief.service.spec.ts"
```

Expected: all 4 tests PASS.

- [ ] **Step 6: Commit**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_FE/atlas-web"
git add src/app/core/api/seo-brief.models.ts src/app/core/api/seo-brief.service.ts src/app/core/api/seo-brief.service.spec.ts
git commit -m "feat: add SSE types and createBriefStream() to seo-brief service"
```

---

### Task 5: Update seo-brief-agent component with live step display

**Files:**
- Modify: `src/app/domains/admin/modules/agents/features/seo-brief-agent.ts`
- Create: `src/app/domains/admin/modules/agents/features/seo-brief-agent.spec.ts`

- [ ] **Step 1: Write the failing component tests**

Create `src/app/domains/admin/modules/agents/features/seo-brief-agent.spec.ts`:

```typescript
import { TestBed } from '@angular/core/testing';
import { SeoBriefAgent } from './seo-brief-agent';
import { SeoBriefService } from '@/app/core/api/seo-brief.service';
import { of, Subject } from 'rxjs';
import type { SseEvent } from '@/app/core/api/seo-brief.models';

describe('SeoBriefAgent signals', () => {
  let fixture: ReturnType<typeof TestBed.createComponent<SeoBriefAgent>>;
  let component: SeoBriefAgent;
  let mockSeoBriefService: { createBriefStream: ReturnType<typeof vi.fn> };

  beforeEach(async () => {
    mockSeoBriefService = { createBriefStream: vi.fn() };

    await TestBed.configureTestingModule({
      imports: [SeoBriefAgent],
      providers: [{ provide: SeoBriefService, useValue: mockSeoBriefService }],
    }).compileComponents();

    fixture = TestBed.createComponent(SeoBriefAgent);
    component = fixture.componentInstance;

    // Set valid input to pass validation in submit()
    component['keywordsText'] = 'personal injury lawyer';
    component['competitorsText'] = 'example.com';
    component['geo'] = 'us';
  });

  it('accumulates step labels in steps signal', () => {
    const subject = new Subject<SseEvent>();
    mockSeoBriefService.createBriefStream.mockReturnValue(subject.asObservable());

    component.submit();
    subject.next({ type: 'step', label: 'Fetching keyword data from SEMrush...' });
    subject.next({ type: 'step', label: 'Expanding keyword cluster...' });

    expect(component['steps']()).toEqual([
      'Fetching keyword data from SEMrush...',
      'Expanding keyword cluster...',
    ]);
  });

  it('sets currentStep to the latest step label', () => {
    const subject = new Subject<SseEvent>();
    mockSeoBriefService.createBriefStream.mockReturnValue(subject.asObservable());

    component.submit();
    subject.next({ type: 'step', label: 'Creating Asana task...' });

    expect(component['currentStep']()).toBe('Creating Asana task...');
  });

  it('clears currentStep when result event arrives', () => {
    const subject = new Subject<SseEvent>();
    mockSeoBriefService.createBriefStream.mockReturnValue(subject.asObservable());

    component.submit();
    subject.next({ type: 'step', label: 'Fetching keyword data from SEMrush...' });
    subject.next({
      type: 'result',
      data: {
        title: 'T', meta_description: 'M', target_keyword: 'kw',
        cluster_keywords: [], h1: 'H', h2_headings: [], internal_link_suggestions: [],
        word_count_target: 500, brief_outline: 'O', confidence_score: 0.9, asana_task_id: '1',
      },
    });

    expect(component['currentStep']()).toBeNull();
    expect(component['result']()).not.toBeNull();
  });

  it('sets submitting to false and error message on error event', () => {
    const subject = new Subject<SseEvent>();
    mockSeoBriefService.createBriefStream.mockReturnValue(subject.asObservable());

    component.submit();
    subject.next({ type: 'error', message: 'SEMrush API returned 429' });

    expect(component['error']()).toBe('SEMrush API returned 429');
    expect(component['submitting']()).toBe(false);
  });

  it('sets submitting to false on done event', () => {
    const subject = new Subject<SseEvent>();
    mockSeoBriefService.createBriefStream.mockReturnValue(subject.asObservable());

    component.submit();
    expect(component['submitting']()).toBe(true);

    subject.next({ type: 'done' });
    expect(component['submitting']()).toBe(false);
  });

  it('resets steps and currentStep on each new submit()', () => {
    const subject1 = new Subject<SseEvent>();
    mockSeoBriefService.createBriefStream.mockReturnValueOnce(subject1.asObservable());

    component.submit();
    subject1.next({ type: 'step', label: 'Fetching keyword data from SEMrush...' });
    subject1.complete();

    const subject2 = new Subject<SseEvent>();
    mockSeoBriefService.createBriefStream.mockReturnValueOnce(subject2.asObservable());

    component.submit();
    expect(component['steps']()).toEqual([]);
    expect(component['currentStep']()).toBeNull();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_FE/atlas-web"
ng test atlas-web --include="src/app/domains/admin/modules/agents/features/seo-brief-agent.spec.ts"
```

Expected: compile errors — `steps`, `currentStep` signals don't exist; `submit()` still calls `createBrief()`.

- [ ] **Step 3: Update seo-brief-agent.ts**

The full replacement for `src/app/domains/admin/modules/agents/features/seo-brief-agent.ts`:

```typescript
import { JsonPipe } from '@angular/common';
import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatButton } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { SeoBriefService } from '@/app/core/api/seo-brief.service';
import { SeoBriefResponseDto } from '@/app/core/api/seo-brief.models';

function splitList(raw: string): string[] {
  return raw
    .split(/[\n,]+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

@Component({
  selector: 'seo-brief-agent',
  imports: [
    FormsModule,
    MatFormFieldModule,
    MatInputModule,
    MatButton,
    MatIconModule,
    MatProgressSpinnerModule,
    JsonPipe,
  ],
  template: `
    <div class="flex flex-col gap-6">
      <div class="grid gap-4 md:grid-cols-1">
        <mat-form-field class="w-full">
          <mat-label>Keyword cluster</mat-label>
          <textarea
            matInput
            rows="3"
            placeholder="One keyword per line, or comma-separated"
            [(ngModel)]="keywordsText"
            name="keywords"
          ></textarea>
        </mat-form-field>

        <mat-form-field class="w-full">
          <mat-label>Geo</mat-label>
          <input
            matInput
            placeholder="e.g. us"
            [(ngModel)]="geo"
            name="geo"
          />
        </mat-form-field>

        <mat-form-field class="w-full">
          <mat-label>Competitors</mat-label>
          <textarea
            matInput
            rows="3"
            placeholder="Domains or names, comma-separated"
            [(ngModel)]="competitorsText"
            name="competitors"
          ></textarea>
        </mat-form-field>
      </div>

      @if (error()) {
        <div
          class="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-200"
        >
          {{ error() }}
        </div>
      }

      <div class="flex items-center gap-3">
        <button
          matButton="filled"
          type="button"
          [disabled]="submitting()"
          (click)="submit()"
        >
          Run agent
        </button>
      </div>

      @if (submitting() || steps().length) {
        <div class="flex flex-col gap-1 text-sm">
          @for (step of steps(); track step) {
            <div class="flex items-center gap-2 text-neutral-500">
              <mat-icon class="text-green-500" style="font-size:16px">check_circle</mat-icon>
              {{ step }}
            </div>
          }
          @if (currentStep()) {
            <div class="flex items-center gap-2 text-neutral-700 dark:text-neutral-300">
              <mat-spinner diameter="16" />
              {{ currentStep() }}
            </div>
          }
        </div>
      }

      @if (result(); as brief) {
        <div
          class="rounded-xl border border-neutral-200 bg-neutral-50/80 p-5 dark:border-white/10 dark:bg-white/5"
        >
          <div class="mb-3 text-sm font-semibold tracking-tight">
            Response
          </div>
          <pre
            class="max-h-[480px] overflow-auto rounded-lg bg-white p-4 text-xs leading-relaxed dark:bg-neutral-900"
            >{{ brief | json }}</pre
          >
        </div>
      }
    </div>
  `,
})
export class SeoBriefAgent {
  private seoBrief = inject(SeoBriefService);

  protected keywordsText = '';
  protected geo = 'us';
  protected competitorsText = '';

  protected submitting = signal(false);
  protected error = signal<string | null>(null);
  protected result = signal<SeoBriefResponseDto | null>(null);
  protected steps = signal<string[]>([]);
  protected currentStep = signal<string | null>(null);

  submit(): void {
    this.error.set(null);
    this.steps.set([]);
    this.currentStep.set(null);
    this.result.set(null);

    const keyword_cluster = splitList(this.keywordsText);
    const competitors = splitList(this.competitorsText);
    if (!keyword_cluster.length) {
      this.error.set('Add at least one keyword.');
      return;
    }
    if (!competitors.length) {
      this.error.set('Add at least one competitor.');
      return;
    }

    this.submitting.set(true);
    this.seoBrief
      .createBriefStream({
        keyword_cluster,
        geo: this.geo?.trim() || 'us',
        competitors,
      })
      .subscribe({
        next: (event) => {
          if (event.type === 'step') {
            this.steps.update((s) => [...s, event.label]);
            this.currentStep.set(event.label);
          } else if (event.type === 'result') {
            this.result.set(event.data);
            this.currentStep.set(null);
          } else if (event.type === 'error') {
            this.error.set(event.message);
            this.submitting.set(false);
          } else if (event.type === 'done') {
            this.submitting.set(false);
          }
        },
        error: (e: Error) => {
          this.error.set(e.message ?? 'Connection failed');
          this.submitting.set(false);
        },
      });
  }
}
```

- [ ] **Step 4: Run component tests to verify they pass**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_FE/atlas-web"
ng test atlas-web --include="src/app/domains/admin/modules/agents/features/seo-brief-agent.spec.ts"
```

Expected: all 6 tests PASS.

- [ ] **Step 5: Run all FE tests to confirm no regressions**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_FE/atlas-web"
ng test atlas-web
```

Expected: all tests PASS (new spec files included).

- [ ] **Step 6: Commit**

```bash
cd "/Users/user/Projects/Atlas OS/AtlasOS_FE/atlas-web"
git add src/app/domains/admin/modules/agents/features/seo-brief-agent.ts src/app/domains/admin/modules/agents/features/seo-brief-agent.spec.ts
git commit -m "feat: update seo-brief-agent component with live SSE step display"
```

---

## Spec Coverage Checklist

| Spec section | Task |
|---|---|
| `AgentRunner.stream()` + `_tool_label()` | Task 1 |
| Tool → label mapping (3 tools + fallback) | Task 1 |
| `agent.stream()` forwarding events | Task 2 |
| SSE route with `StreamingResponse` + headers | Task 3 |
| `done` event emitted after stream closes | Task 3 |
| `{"type":"error"}` emitted for mid-stream failures | Task 3 |
| HTTP 422 for bad request body | Task 3 |
| SSE event union types in models | Task 4 |
| `createBriefStream()` using fetch + ReadableStream | Task 4 |
| Chunked buffer reassembly | Task 4 |
| `steps` signal accumulates labels | Task 5 |
| `currentStep` signal tracks active step | Task 5 |
| `currentStep` cleared on `result` event | Task 5 |
| `submitting` cleared on `done` / `error` | Task 5 |
| Template: step list + spinner for currentStep | Task 5 |
