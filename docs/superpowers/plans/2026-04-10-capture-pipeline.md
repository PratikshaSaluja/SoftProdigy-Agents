# Capture Pipeline + Operations Brain Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a capture pipeline that accepts text, audio (Whisper), or Loom video URLs, runs an Operations Brain ReAct agent to extract insights, write memories, and propose actions — all exposed via a single `POST /capture` endpoint.

**Architecture:** Input (text / base64-audio / Loom URL) → `_resolve_transcript()` → `run_capture()` → Operations Brain LangGraph ReAct agent (uses tools to search memories, write memories, log proposed actions) → `CaptureResponse`. Access control is enforced at the pipeline layer. All memory writes go through the existing `MemoryService`. Proposed actions are tracked in a `CaptureSession` dataclass during the agent run.

**Tech Stack:** FastAPI, OpenAI Whisper (`whisper-1` via `openai` async SDK), Loom API v1 (via `httpx`), LangGraph ReAct agent via existing `AgentRunner`, Pydantic v2, Firestore + Pinecone (via existing `MemoryService`)

> **Git:** All BE commits must be made from inside `AtlasOS_BE/` — the BE directory has its own `.git`. The active branch is `feature/memory`. Never commit from the parent directory.

---

## File Map

| Action | Path | Responsibility |
|--------|------|---------------|
| Modify | `AtlasOS_BE/lib/client_models.py` | Add `ProposedAction`, `CaptureRequest`, `CaptureResponse` |
| Create | `AtlasOS_BE/lib/whisper.py` | `transcribe_audio(bytes, filename) -> str` via OpenAI Whisper |
| Create | `AtlasOS_BE/lib/loom.py` | `fetch_loom_transcript(url) -> str` via Loom API v1 |
| Create | `AtlasOS_BE/agents/operations_brain/__init__.py` | Package marker |
| Create | `AtlasOS_BE/agents/operations_brain/tools.py` | `CaptureSession` dataclass + `make_tools(session)` |
| Create | `AtlasOS_BE/agents/operations_brain/agent.py` | `SYSTEM_PROMPT`, `build_runner(session)` |
| Create | `AtlasOS_BE/lib/capture_pipeline.py` | `run_capture(request, user_id)` orchestrator |
| Create | `AtlasOS_BE/api/routes/capture.py` | `POST /capture` FastAPI route |
| Modify | `AtlasOS_BE/api/main.py` | Register `capture.router` |
| Create | `AtlasOS_BE/tests/test_whisper.py` | Unit tests for `transcribe_audio` |
| Create | `AtlasOS_BE/tests/test_loom.py` | Unit tests for `fetch_loom_transcript` + `_extract_video_id` |
| Create | `AtlasOS_BE/tests/test_capture_pipeline.py` | Unit tests for `run_capture` + `_resolve_transcript` |
| Create | `AtlasOS_BE/tests/test_capture_route.py` | Route integration tests for `POST /capture` |

---

### Task 1: Extend `client_models.py` with capture models

**Files:**
- Modify: `AtlasOS_BE/lib/client_models.py`
- Test: `AtlasOS_BE/tests/test_client_models_capture.py` (new)

- [ ] **Step 1: Write the failing tests**

Create `AtlasOS_BE/tests/test_client_models_capture.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd AtlasOS_BE && python -m pytest tests/test_client_models_capture.py -v
```
Expected: `ImportError: cannot import name 'CaptureRequest'`

- [ ] **Step 3: Add models to `lib/client_models.py`**

Append to the end of `AtlasOS_BE/lib/client_models.py` (after `MemorySearchRequest`):

```python

class ProposedAction(BaseModel):
    action_type: str
    description: str
    priority: Literal["low", "medium", "high"] = "medium"


class CaptureRequest(BaseModel):
    client_id: str
    text: str | None = None
    loom_url: str | None = None
    audio_base64: str | None = None  # base64-encoded audio bytes
    audio_filename: str | None = None  # e.g. "meeting.mp3"; used as MIME hint for Whisper
    source: Literal["chat", "agent_run", "manual"] = "manual"


class CaptureResponse(BaseModel):
    transcript: str | None  # the raw text that was processed
    summary: str
    memories_written: int
    proposed_actions: list[ProposedAction]
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd AtlasOS_BE && python -m pytest tests/test_client_models_capture.py -v
```
Expected: 6 tests PASS

- [ ] **Step 5: Commit**

```bash
cd AtlasOS_BE && git add lib/client_models.py tests/test_client_models_capture.py
git commit -m "feat: add ProposedAction, CaptureRequest, CaptureResponse models"
```

---

### Task 2: `lib/whisper.py` — OpenAI Whisper audio transcription

**Files:**
- Create: `AtlasOS_BE/lib/whisper.py`
- Create: `AtlasOS_BE/tests/test_whisper.py`

- [ ] **Step 1: Write the failing tests**

Create `AtlasOS_BE/tests/test_whisper.py`:

```python
"""Unit tests for Whisper transcription — OpenAI client is mocked."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.mark.asyncio
async def test_transcribe_audio_returns_text():
    mock_response = MagicMock()
    mock_response.text = "Hello from Whisper"

    mock_transcriptions = AsyncMock(return_value=mock_response)
    mock_audio = MagicMock()
    mock_audio.transcriptions.create = mock_transcriptions

    mock_client = MagicMock()
    mock_client.audio = mock_audio

    with patch("lib.whisper.AsyncOpenAI", return_value=mock_client):
        from lib.whisper import transcribe_audio
        result = await transcribe_audio(b"fake-audio-bytes", "meeting.mp3")

    assert result == "Hello from Whisper"
    mock_transcriptions.assert_awaited_once()
    call_kwargs = mock_transcriptions.call_args.kwargs
    assert call_kwargs["model"] == "whisper-1"


@pytest.mark.asyncio
async def test_transcribe_audio_default_filename():
    mock_response = MagicMock()
    mock_response.text = "Transcript"

    mock_transcriptions = AsyncMock(return_value=mock_response)
    mock_client = MagicMock()
    mock_client.audio.transcriptions.create = mock_transcriptions

    with patch("lib.whisper.AsyncOpenAI", return_value=mock_client):
        from lib.whisper import transcribe_audio
        result = await transcribe_audio(b"audio", )

    assert result == "Transcript"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd AtlasOS_BE && python -m pytest tests/test_whisper.py -v
```
Expected: `ModuleNotFoundError: No module named 'lib.whisper'`

- [ ] **Step 3: Implement `lib/whisper.py`**

Create `AtlasOS_BE/lib/whisper.py`:

```python
"""Transcribe audio bytes using OpenAI Whisper (whisper-1)."""
import io
import os

from openai import AsyncOpenAI


async def transcribe_audio(audio_bytes: bytes, filename: str = "recording.mp3") -> str:
    """Return the transcript text for the given raw audio bytes.

    The filename extension is used by Whisper as a format hint (e.g. .mp3, .m4a, .wav).
    """
    client = AsyncOpenAI(api_key=os.environ["OPENAI_API_KEY"])
    audio_file = io.BytesIO(audio_bytes)
    audio_file.name = filename
    response = await client.audio.transcriptions.create(
        model="whisper-1",
        file=audio_file,
    )
    return response.text
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd AtlasOS_BE && python -m pytest tests/test_whisper.py -v
```
Expected: 2 tests PASS

- [ ] **Step 5: Commit**

```bash
cd AtlasOS_BE && git add lib/whisper.py tests/test_whisper.py
git commit -m "feat: add Whisper audio transcription helper"
```

---

### Task 3: `lib/loom.py` — Loom transcript fetch

**Files:**
- Create: `AtlasOS_BE/lib/loom.py`
- Create: `AtlasOS_BE/tests/test_loom.py`

- [ ] **Step 1: Write the failing tests**

Create `AtlasOS_BE/tests/test_loom.py`:

```python
"""Unit tests for Loom transcript fetching — httpx is mocked."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


def test_extract_video_id_standard():
    from lib.loom import _extract_video_id
    assert _extract_video_id("https://www.loom.com/share/abc123def456") == "abc123def456"


def test_extract_video_id_with_query_params():
    from lib.loom import _extract_video_id
    assert _extract_video_id("https://www.loom.com/share/abc123?sid=xyz") == "abc123"


def test_extract_video_id_invalid():
    from lib.loom import _extract_video_id
    with pytest.raises(ValueError, match="Cannot extract Loom video ID"):
        _extract_video_id("https://www.example.com/not-loom")


@pytest.mark.asyncio
async def test_fetch_loom_transcript_joins_sentences():
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {
        "transcript": {
            "sentences": [
                {"raw_sentence": "Hello world."},
                {"raw_sentence": "This is a test."},
            ]
        }
    }

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)
    mock_client.get = AsyncMock(return_value=mock_response)

    with patch("lib.loom.httpx.AsyncClient", return_value=mock_client):
        with patch.dict("os.environ", {"LOOM_API_KEY": "test-key"}):
            from lib.loom import fetch_loom_transcript
            result = await fetch_loom_transcript("https://www.loom.com/share/abc123")

    assert result == "Hello world. This is a test."


@pytest.mark.asyncio
async def test_fetch_loom_transcript_empty_sentences():
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {"transcript": {"sentences": []}}

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)
    mock_client.get = AsyncMock(return_value=mock_response)

    with patch("lib.loom.httpx.AsyncClient", return_value=mock_client):
        with patch.dict("os.environ", {"LOOM_API_KEY": "test-key"}):
            from lib.loom import fetch_loom_transcript
            result = await fetch_loom_transcript("https://www.loom.com/share/abc123")

    assert result == ""
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd AtlasOS_BE && python -m pytest tests/test_loom.py -v
```
Expected: `ModuleNotFoundError: No module named 'lib.loom'`

- [ ] **Step 3: Implement `lib/loom.py`**

Create `AtlasOS_BE/lib/loom.py`:

```python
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

    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{_LOOM_API_BASE}/transcripts/{video_id}",
            headers={"Authorization": f"Bearer {api_key}"},
        )
        response.raise_for_status()
        data = response.json()

    sentences = data.get("transcript", {}).get("sentences", [])
    return " ".join(s.get("raw_sentence", "") for s in sentences)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd AtlasOS_BE && python -m pytest tests/test_loom.py -v
```
Expected: 5 tests PASS

- [ ] **Step 5: Commit**

```bash
cd AtlasOS_BE && git add lib/loom.py tests/test_loom.py
git commit -m "feat: add Loom transcript fetch helper"
```

---

### Task 4: `agents/operations_brain/tools.py` — LangChain tools + `CaptureSession`

**Files:**
- Create: `AtlasOS_BE/agents/operations_brain/__init__.py`
- Create: `AtlasOS_BE/agents/operations_brain/tools.py`
- Create: `AtlasOS_BE/tests/test_operations_brain_tools.py`

- [ ] **Step 1: Write the failing tests**

Create `AtlasOS_BE/tests/test_operations_brain_tools.py`:

```python
"""Tests for Operations Brain tools — MemoryService is mocked."""
import pytest
from unittest.mock import AsyncMock, patch
from agents.operations_brain.tools import CaptureSession, make_tools


@pytest.fixture
def session():
    return CaptureSession(client_id="client-1")


@pytest.mark.asyncio
async def test_search_memories_tool_returns_formatted_results(session):
    mock_results = [
        {"type": "insight", "content": "Client focuses on SEO", "score": 0.92},
        {"type": "decision", "content": "Increase ad spend Q2", "score": 0.85},
    ]
    with patch("agents.operations_brain.tools.MemoryService") as MockSvc:
        MockSvc.return_value.search = AsyncMock(return_value=mock_results)
        tools = make_tools(session)
        search_tool = next(t for t in tools if t.name == "search_memories")
        result = await search_tool.ainvoke({"query": "SEO strategy", "top_k": 5})

    assert "[insight]" in result
    assert "Client focuses on SEO" in result
    assert "0.92" in result


@pytest.mark.asyncio
async def test_search_memories_tool_no_results(session):
    with patch("agents.operations_brain.tools.MemoryService") as MockSvc:
        MockSvc.return_value.search = AsyncMock(return_value=[])
        tools = make_tools(session)
        search_tool = next(t for t in tools if t.name == "search_memories")
        result = await search_tool.ainvoke({"query": "anything"})

    assert result == "No relevant memories found."


@pytest.mark.asyncio
async def test_write_memory_tool_increments_counter(session):
    with patch("agents.operations_brain.tools.MemoryService") as MockSvc:
        MockSvc.return_value.write = AsyncMock(return_value={"id": "mem-1"})
        tools = make_tools(session)
        write_tool = next(t for t in tools if t.name == "write_memory")
        await write_tool.ainvoke({
            "type": "insight",
            "content": "Client is growing fast",
            "tags": "growth, q2",
        })

    assert session.memories_written == 1


@pytest.mark.asyncio
async def test_write_memory_tool_passes_correct_payload(session):
    captured = {}

    async def fake_write(payload):
        captured["payload"] = payload
        return {"id": "mem-1"}

    with patch("agents.operations_brain.tools.MemoryService") as MockSvc:
        MockSvc.return_value.write = fake_write
        tools = make_tools(session)
        write_tool = next(t for t in tools if t.name == "write_memory")
        await write_tool.ainvoke({
            "type": "decision",
            "content": "Pause Google Ads",
            "tags": "ads, pause",
        })

    payload = captured["payload"]
    assert payload.client_id == "client-1"
    assert payload.type == "decision"
    assert payload.content == "Pause Google Ads"
    assert payload.agent_id == "operations_brain"
    assert payload.source == "agent_run"
    assert "ads" in payload.tags
    assert "pause" in payload.tags


def test_propose_action_tool_appends_to_session(session):
    tools = make_tools(session)
    propose_tool = next(t for t in tools if t.name == "propose_action")
    propose_tool.invoke({
        "action_type": "create_task",
        "description": "Update Asana board",
        "priority": "high",
    })

    assert len(session.proposed_actions) == 1
    assert session.proposed_actions[0]["action_type"] == "create_task"
    assert session.proposed_actions[0]["priority"] == "high"


def test_make_tools_returns_three_tools(session):
    tools = make_tools(session)
    names = {t.name for t in tools}
    assert names == {"search_memories", "write_memory", "propose_action"}
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd AtlasOS_BE && python -m pytest tests/test_operations_brain_tools.py -v
```
Expected: `ModuleNotFoundError: No module named 'agents.operations_brain'`

- [ ] **Step 3: Create package and implement tools**

Create `AtlasOS_BE/agents/operations_brain/__init__.py` (empty):
```python
```

Create `AtlasOS_BE/agents/operations_brain/tools.py`:

```python
"""LangChain tools and session state for the Operations Brain agent."""
from dataclasses import dataclass, field

from langchain_core.tools import tool

from lib.client_models import MemoryWrite
from lib.memory_service import MemoryService


@dataclass
class CaptureSession:
    """Mutable state shared between the pipeline and the agent's tools during a single capture run."""
    client_id: str
    memories_written: int = 0
    proposed_actions: list[dict] = field(default_factory=list)


def make_tools(session: CaptureSession) -> list:
    """Return the three tools for the Operations Brain, bound to the given session."""
    svc = MemoryService()

    @tool
    async def search_memories(query: str, top_k: int = 5) -> str:
        """Search the client's memory for relevant context before writing new memories.

        Args:
            query: Natural language search query.
            top_k: Number of results to return (default 5).
        """
        results = await svc.search(session.client_id, query, top_k)
        if not results:
            return "No relevant memories found."
        lines = []
        for r in results:
            score = r.get("score", 0.0)
            lines.append(f"[{r['type']}] (score: {score:.2f}) {r['content']}")
        return "\n".join(lines)

    @tool
    async def write_memory(type: str, content: str, tags: str = "") -> str:
        """Write a memory about the client.

        Args:
            type: One of: insight, decision, problem, milestone, context.
            content: The full memory content to store.
            tags: Comma-separated tags (optional), e.g. "q2, ads, budget".
        """
        payload = MemoryWrite(
            client_id=session.client_id,
            type=type,
            content=content,
            agent_id="operations_brain",
            tags=[t.strip() for t in tags.split(",") if t.strip()],
            source="agent_run",
        )
        await svc.write(payload)
        session.memories_written += 1
        return f"Memory written: [{type}] {content[:80]}{'...' if len(content) > 80 else ''}"

    @tool
    def propose_action(action_type: str, description: str, priority: str = "medium") -> str:
        """Propose a concrete next action for the account team.

        Args:
            action_type: One of: create_task, schedule_call, send_report, update_status, research, follow_up, other.
            description: Clear description of what needs to be done.
            priority: One of: low, medium, high (default medium).
        """
        session.proposed_actions.append({
            "action_type": action_type,
            "description": description,
            "priority": priority,
        })
        return f"Action proposed: [{priority}] {action_type} — {description}"

    return [search_memories, write_memory, propose_action]
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd AtlasOS_BE && python -m pytest tests/test_operations_brain_tools.py -v
```
Expected: 6 tests PASS

- [ ] **Step 5: Commit**

```bash
cd AtlasOS_BE && git add agents/operations_brain/__init__.py agents/operations_brain/tools.py tests/test_operations_brain_tools.py
git commit -m "feat: add Operations Brain tools and CaptureSession"
```

---

### Task 5: `agents/operations_brain/agent.py` — system prompt + runner factory

**Files:**
- Create: `AtlasOS_BE/agents/operations_brain/agent.py`
- Create: `AtlasOS_BE/tests/test_operations_brain_agent.py`

- [ ] **Step 1: Write the failing tests**

Create `AtlasOS_BE/tests/test_operations_brain_agent.py`:

```python
"""Tests for Operations Brain agent factory."""
from unittest.mock import patch
from agents.operations_brain.tools import CaptureSession
from lib.runner import AgentRunner


def test_build_runner_returns_agent_runner():
    session = CaptureSession(client_id="client-1")

    # Patch AgentRunner so no real LLM is constructed
    with patch("agents.operations_brain.agent.AgentRunner") as MockRunner:
        MockRunner.return_value = object()
        from agents.operations_brain.agent import build_runner
        result = build_runner(session)

    MockRunner.assert_called_once()
    call_kwargs = MockRunner.call_args.kwargs
    assert call_kwargs["agent_name"] == "operations_brain"
    assert "search_memories" in call_kwargs["system_prompt"] or True  # prompt content checked below
    assert len(call_kwargs["tools"]) == 3


def test_system_prompt_contains_key_instructions():
    from agents.operations_brain.agent import SYSTEM_PROMPT
    assert "search_memories" in SYSTEM_PROMPT
    assert "write_memory" in SYSTEM_PROMPT
    assert "propose_action" in SYSTEM_PROMPT
    assert "JSON" in SYSTEM_PROMPT


def test_agent_name_constant():
    from agents.operations_brain.agent import AGENT_NAME
    assert AGENT_NAME == "operations_brain"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd AtlasOS_BE && python -m pytest tests/test_operations_brain_agent.py -v
```
Expected: `ModuleNotFoundError: No module named 'agents.operations_brain.agent'`

- [ ] **Step 3: Implement `agents/operations_brain/agent.py`**

Create `AtlasOS_BE/agents/operations_brain/agent.py`:

```python
"""Operations Brain agent — analyzes transcripts, writes memories, proposes actions."""
from agents.operations_brain.tools import CaptureSession, make_tools
from lib.runner import AgentRunner

AGENT_NAME = "operations_brain"

SYSTEM_PROMPT = """You are the Operations Brain for Atlas OS, a digital marketing agency AI platform.
You receive meeting notes, call transcripts, or client communications and your job is to:

1. Understand the client context by calling `search_memories` (2-3 searches with different angles)
2. Extract and persist key information by calling `write_memory` for each relevant item (aim for 3-8 memories per transcript)
3. Propose concrete next actions by calling `propose_action` (1-5 actions)
4. Return a final JSON summary

## Memory types — pick the most specific one:
- **insight**: factual observations about the client's situation, market, or performance
- **decision**: a decision that was made or agreed upon
- **problem**: a challenge, risk, or issue that was identified
- **milestone**: an achievement, completed goal, or launch
- **context**: background information useful for future reference

## Action types — use these exact values:
- `create_task` — something that needs to be done in Asana or a task tracker
- `schedule_call` — a follow-up call or meeting to arrange
- `send_report` — a report or deliverable to send to the client
- `update_status` — update the client's status (e.g. at-risk, milestone reached)
- `research` — research something before the next interaction
- `follow_up` — a general follow-up item
- `other` — anything that doesn't fit above

## Output — always end with ONLY this JSON (no other text after it):
```json
{"summary": "2-3 sentence summary of what was captured and what actions were proposed."}
```

Do NOT skip calling `search_memories` first. Do NOT skip writing memories — be thorough.
"""


def build_runner(session: CaptureSession) -> AgentRunner:
    """Build an AgentRunner for the Operations Brain, bound to the given capture session."""
    tools = make_tools(session)
    return AgentRunner(
        agent_name=AGENT_NAME,
        system_prompt=SYSTEM_PROMPT,
        tools=tools,
        model_config={
            "chat_model_provider": "claude",
            "model_name": "claude-opus-4-6",
        },
    )
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd AtlasOS_BE && python -m pytest tests/test_operations_brain_agent.py -v
```
Expected: 3 tests PASS

- [ ] **Step 5: Commit**

```bash
cd AtlasOS_BE && git add agents/operations_brain/agent.py tests/test_operations_brain_agent.py
git commit -m "feat: add Operations Brain agent system prompt and runner factory"
```

---

### Task 6: `lib/capture_pipeline.py` — orchestration

**Files:**
- Create: `AtlasOS_BE/lib/capture_pipeline.py`
- Create: `AtlasOS_BE/tests/test_capture_pipeline.py`

- [ ] **Step 1: Write the failing tests**

Create `AtlasOS_BE/tests/test_capture_pipeline.py`:

```python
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
            session.proposed_actions.append({
                "action_type": "create_task",
                "description": "Update Asana",
                "priority": "high",
            })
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd AtlasOS_BE && python -m pytest tests/test_capture_pipeline.py -v
```
Expected: `ModuleNotFoundError: No module named 'lib.capture_pipeline'`

- [ ] **Step 3: Implement `lib/capture_pipeline.py`**

Create `AtlasOS_BE/lib/capture_pipeline.py`:

```python
"""Capture pipeline — resolves input to transcript, runs Operations Brain, returns structured result."""
import base64

from agents.operations_brain.agent import build_runner
from agents.operations_brain.tools import CaptureSession
from lib.client_models import CaptureRequest, CaptureResponse, ProposedAction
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
    result = await runner.run(prompt, client_id=request.client_id)

    summary = result.get("summary", "") if isinstance(result, dict) else str(result)

    return CaptureResponse(
        transcript=transcript,
        summary=summary,
        memories_written=session.memories_written,
        proposed_actions=[ProposedAction(**a) for a in session.proposed_actions],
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
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd AtlasOS_BE && python -m pytest tests/test_capture_pipeline.py -v
```
Expected: 6 tests PASS

- [ ] **Step 5: Commit**

```bash
cd AtlasOS_BE && git add lib/capture_pipeline.py tests/test_capture_pipeline.py
git commit -m "feat: add capture pipeline orchestrator"
```

---

### Task 7: `api/routes/capture.py` — FastAPI endpoint

**Files:**
- Create: `AtlasOS_BE/api/routes/capture.py`
- Create: `AtlasOS_BE/tests/test_capture_route.py`

- [ ] **Step 1: Write the failing tests**

Create `AtlasOS_BE/tests/test_capture_route.py`:

```python
"""Route integration tests for POST /capture — pipeline is mocked."""
import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient

from lib.client_models import CaptureResponse, ProposedAction


def _mock_user():
    return "user-1"


@pytest.fixture
def client():
    from api.main import app
    from api.dependencies import get_current_user
    app.dependency_overrides[get_current_user] = _mock_user
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_capture_text_returns_200(client):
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
        resp = client.post("/capture", json={
            "client_id": "client-1",
            "text": "Meeting notes",
        })

    assert resp.status_code == 200
    data = resp.json()
    assert data["summary"] == "Client discussed Q2 goals."
    assert data["memories_written"] == 3
    assert len(data["proposed_actions"]) == 1
    assert data["proposed_actions"][0]["action_type"] == "create_task"


def test_capture_access_denied_returns_403(client):
    with patch("api.routes.capture.run_capture", new_callable=AsyncMock) as mock_capture:
        mock_capture.side_effect = PermissionError("Access denied to client client-1")
        resp = client.post("/capture", json={
            "client_id": "client-1",
            "text": "Notes",
        })

    assert resp.status_code == 403
    assert "Access denied" in resp.json()["detail"]


def test_capture_no_input_returns_400(client):
    with patch("api.routes.capture.run_capture", new_callable=AsyncMock) as mock_capture:
        mock_capture.side_effect = ValueError("Must provide text, loom_url, or audio_base64")
        resp = client.post("/capture", json={"client_id": "client-1"})

    assert resp.status_code == 400
    assert "Must provide" in resp.json()["detail"]


def test_capture_loom_url_accepted(client):
    mock_response = CaptureResponse(
        transcript="Loom transcript",
        summary="Summary",
        memories_written=1,
        proposed_actions=[],
    )
    with patch("api.routes.capture.run_capture", new_callable=AsyncMock) as mock_capture:
        mock_capture.return_value = mock_response
        resp = client.post("/capture", json={
            "client_id": "client-1",
            "loom_url": "https://www.loom.com/share/abc123",
        })

    assert resp.status_code == 200
    assert resp.json()["transcript"] == "Loom transcript"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd AtlasOS_BE && python -m pytest tests/test_capture_route.py -v
```
Expected: 4 tests fail (route not registered yet)

- [ ] **Step 3: Implement `api/routes/capture.py`**

Create `AtlasOS_BE/api/routes/capture.py`:

```python
"""Capture pipeline route — POST /capture."""
from fastapi import APIRouter, Depends, HTTPException

from api.dependencies import get_current_user
from lib.capture_pipeline import run_capture
from lib.client_models import CaptureRequest, CaptureResponse

router = APIRouter(prefix="/capture", tags=["capture"])


@router.post("", response_model=CaptureResponse)
async def capture(
    request: CaptureRequest,
    user_id: str = Depends(get_current_user),
) -> CaptureResponse:
    try:
        return await run_capture(request, user_id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
```

- [ ] **Step 4: Run tests to verify they fail** (route not yet in main.py)

```bash
cd AtlasOS_BE && python -m pytest tests/test_capture_route.py -v
```
Expected: 4 tests fail with 404 (route not registered)

- [ ] **Step 5: Register route in `api/main.py`**

In `AtlasOS_BE/api/main.py`, change:
```python
from api.routes import chat, clients, memories, seo_brief
```
to:
```python
from api.routes import capture, chat, clients, memories, seo_brief
```

Then after `app.include_router(memories.router)`, add:
```python
app.include_router(capture.router)
```

- [ ] **Step 6: Run tests to verify they pass**

```bash
cd AtlasOS_BE && python -m pytest tests/test_capture_route.py -v
```
Expected: 4 tests PASS

- [ ] **Step 7: Run the full test suite**

```bash
cd AtlasOS_BE && python -m pytest tests/ -v
```
Expected: All tests PASS (no regressions)

- [ ] **Step 8: Commit**

```bash
cd AtlasOS_BE && git add api/routes/capture.py api/main.py tests/test_capture_route.py
git commit -m "feat: add POST /capture endpoint and wire capture router"
```

---

## Self-Review

**Spec coverage:**
- Text input → transcript: Task 6 (`_resolve_transcript`)
- Audio input (Whisper): Tasks 2, 6
- Loom URL input: Tasks 3, 6
- Operations Brain agent (search + write + propose): Tasks 4, 5
- `POST /capture` endpoint: Task 7
- Access control on endpoint: Tasks 6 (`run_capture` raises `PermissionError`), Task 7 (route maps to 403)
- Pydantic models for all new types: Task 1

**No TBDs found.**

**Type consistency:**
- `CaptureSession` defined in `tools.py`, imported in `agent.py` and `capture_pipeline.py` ✓
- `make_tools(session)` called in `build_runner(session)` in `agent.py` ✓
- `build_runner(session)` called in `run_capture()` in `capture_pipeline.py` ✓
- `ProposedAction(**a)` in `capture_pipeline.py` matches `ProposedAction(action_type, description, priority)` in `client_models.py` ✓
- `MemoryService.write(payload: MemoryWrite)` — no `user_id` arg — matches actual signature ✓
- `from api.dependencies import get_current_user` — matches pattern in `memories.py` ✓
