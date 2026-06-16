# SEO Brief Agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a clean, greenfield SEO Brief Agent on LangGraph + LangSmith, served via a FastAPI `POST /seo-brief` endpoint, with a reusable `AgentRunner` base class.

**Architecture:** Layered monorepo — `lib/runner.py` is the generic agent shell, `agents/seo_brief/` holds all domain logic, `api/` is the thin HTTP layer. Each unit has one responsibility and communicates through well-defined interfaces. No custom token tracking — LangSmith handles all observability.

**Tech Stack:** Python 3.11+, LangGraph, langchain-anthropic, LangSmith, FastAPI, uvicorn, Pydantic v2, SEMrush API, Asana REST API, pytest, pytest-asyncio

---

## File Map

| File | Action | Responsibility |
|---|---|---|
| `requirements.txt` | Create | All Python dependencies |
| `.env.example` | Create | Required environment variables |
| `.gitignore` | Create | Ignore `.env`, `__pycache__`, `*.db` |
| `pyproject.toml` | Create | pytest asyncio config |
| `agents/__init__.py` | Create | Package marker |
| `agents/seo_brief/__init__.py` | Create | Package marker |
| `agents/seo_brief/schema.py` | Create | `SEOBriefRequest` + `SEOBrief` Pydantic models |
| `agents/seo_brief/tools.py` | Create | `@tool` functions for SEMrush + Asana |
| `agents/seo_brief/agent.py` | Create | System prompt, graph wiring, `run()` entry point |
| `lib/__init__.py` | Create | Package marker |
| `lib/runner.py` | Create | `AgentRunner` base class |
| `api/__init__.py` | Create | Package marker |
| `api/routes/__init__.py` | Create | Package marker |
| `api/routes/seo_brief.py` | Create | `POST /seo-brief` route |
| `api/main.py` | Create | FastAPI app, exception handlers |
| `run.py` | Create | uvicorn entrypoint |
| `tests/__init__.py` | Create | Package marker |
| `tests/conftest.py` | Create | Env var defaults for test isolation |
| `tests/lib/__init__.py` | Create | Package marker |
| `tests/lib/test_runner.py` | Create | Unit tests for `AgentRunner` helpers |
| `tests/agents/__init__.py` | Create | Package marker |
| `tests/agents/seo_brief/__init__.py` | Create | Package marker |
| `tests/agents/seo_brief/test_schema.py` | Create | Pydantic validation tests |
| `tests/agents/seo_brief/test_tools.py` | Create | Tool tests with mocked HTTP |
| `tests/agents/seo_brief/test_agent.py` | Create | Agent tests with mocked runner |
| `tests/api/__init__.py` | Create | Package marker |
| `tests/api/test_seo_brief_route.py` | Create | API tests with FastAPI TestClient |

---

## Task 1: Project Scaffolding

**Files:**
- Create: `requirements.txt`, `.env.example`, `.gitignore`, `pyproject.toml`
- Create: all `__init__.py` files listed above
- Create: `tests/conftest.py`

- [ ] **Step 1: Create `requirements.txt`**

```
langgraph>=0.2
langchain-anthropic>=0.3
langchain-core>=0.3
langsmith>=0.1
pydantic>=2.0
requests>=2.31
python-dotenv>=1.0
fastapi>=0.110
uvicorn[standard]>=0.27
pytest>=8.0
pytest-asyncio>=0.23
httpx>=0.27
```

- [ ] **Step 2: Create `.env.example`**

```
ANTHROPIC_API_KEY=
SEMRUSH_API_KEY=
ASANA_ACCESS_TOKEN=
ASANA_PROJECT_GID=
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=
LANGCHAIN_PROJECT=atlas-os
DEFAULT_MODEL=claude-opus-4-6
```

- [ ] **Step 3: Create `.gitignore`**

```
.env
__pycache__/
*.py[cod]
*.db
.pytest_cache/
dist/
*.egg-info/
```

- [ ] **Step 4: Create `pyproject.toml`**

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
```

- [ ] **Step 5: Create all `__init__.py` and `conftest.py` files**

Create empty `__init__.py` at each of these paths:
- `agents/__init__.py`
- `agents/seo_brief/__init__.py`
- `lib/__init__.py`
- `api/__init__.py`
- `api/routes/__init__.py`
- `tests/__init__.py`
- `tests/lib/__init__.py`
- `tests/agents/__init__.py`
- `tests/agents/seo_brief/__init__.py`
- `tests/api/__init__.py`

Create `tests/conftest.py` (sets env var defaults before any module import, preventing `ChatAnthropic` init failures during test collection):

```python
import os

# Set dummy values before any agent module is imported.
# Real values in .env override these for integration runs.
os.environ.setdefault("ANTHROPIC_API_KEY", "test-api-key-not-real")
os.environ.setdefault("SEMRUSH_API_KEY", "test-semrush-key")
os.environ.setdefault("ASANA_ACCESS_TOKEN", "test-asana-token")
os.environ.setdefault("ASANA_PROJECT_GID", "test-project-gid")
```

- [ ] **Step 6: Install dependencies**

```bash
pip install -r requirements.txt
```

Expected: all packages install without errors.

- [ ] **Step 7: Verify pytest discovers tests (empty run)**

```bash
pytest tests/ --collect-only
```

Expected: `no tests ran` with 0 errors (directories exist, collections succeed).

- [ ] **Step 8: Commit**

```bash
git add requirements.txt .env.example .gitignore pyproject.toml \
        agents/ lib/ api/ tests/ run.py
git commit -m "chore: scaffold atlas-os project structure"
```

---

## Task 2: Pydantic Schemas

**Files:**
- Create: `agents/seo_brief/schema.py`
- Test: `tests/agents/seo_brief/test_schema.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/agents/seo_brief/test_schema.py`:

```python
import pytest
from pydantic import ValidationError

from agents.seo_brief.schema import SEOBrief, SEOBriefRequest


class TestSEOBriefRequest:
    def test_defaults(self):
        req = SEOBriefRequest(keyword_cluster=["kw"], competitors=["example.com"])
        assert req.geo == "us"
        assert req.client_id == "default"

    def test_custom_values(self):
        req = SEOBriefRequest(
            keyword_cluster=["injury lawyer"],
            geo="uk",
            competitors=["rival.com"],
            client_id="client_1",
        )
        assert req.geo == "uk"
        assert req.client_id == "client_1"


class TestSEOBrief:
    def _valid_data(self):
        return {
            "title": "Best Injury Lawyer",
            "meta_description": "Find the best injury lawyer near you.",
            "target_keyword": "injury lawyer",
            "cluster_keywords": ["accident lawyer"],
            "h1": "Top Injury Lawyers",
            "h2_headings": ["How to Choose"],
            "internal_link_suggestions": ["/contact"],
            "word_count_target": 1500,
            "brief_outline": "This covers injury law. It explains how to choose. It covers costs.",
            "confidence_score": 0.9,
            "asana_task_id": "12345",
        }

    def test_valid(self):
        brief = SEOBrief(**self._valid_data())
        assert brief.title == "Best Injury Lawyer"

    def test_meta_description_over_160_chars_raises(self):
        data = self._valid_data()
        data["meta_description"] = "x" * 161
        with pytest.raises(ValidationError):
            SEOBrief(**data)

    def test_confidence_score_above_1_raises(self):
        data = self._valid_data()
        data["confidence_score"] = 1.1
        with pytest.raises(ValidationError):
            SEOBrief(**data)

    def test_confidence_score_below_0_raises(self):
        data = self._valid_data()
        data["confidence_score"] = -0.1
        with pytest.raises(ValidationError):
            SEOBrief(**data)
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/agents/seo_brief/test_schema.py -v
```

Expected: `ERROR` — `ModuleNotFoundError: No module named 'agents.seo_brief.schema'`

- [ ] **Step 3: Implement `agents/seo_brief/schema.py`**

```python
from pydantic import BaseModel, Field


class SEOBriefRequest(BaseModel):
    keyword_cluster: list[str]
    geo: str = "us"
    competitors: list[str]
    client_id: str = "default"


class SEOBrief(BaseModel):
    title: str
    meta_description: str = Field(max_length=160)
    target_keyword: str
    cluster_keywords: list[str]
    h1: str
    h2_headings: list[str]
    internal_link_suggestions: list[str]
    word_count_target: int
    brief_outline: str
    confidence_score: float = Field(ge=0.0, le=1.0)
    asana_task_id: str
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/agents/seo_brief/test_schema.py -v
```

Expected: `5 passed`

- [ ] **Step 5: Commit**

```bash
git add agents/seo_brief/schema.py tests/agents/seo_brief/test_schema.py
git commit -m "feat: add SEOBriefRequest and SEOBrief Pydantic schemas"
```

---

## Task 3: AgentRunner Base Class

**Files:**
- Create: `lib/runner.py`
- Test: `tests/lib/test_runner.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/lib/test_runner.py`:

```python
import pytest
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/lib/test_runner.py -v
```

Expected: `ERROR` — `ModuleNotFoundError: No module named 'lib.runner'`

- [ ] **Step 3: Implement `lib/runner.py`**

```python
"""
AgentRunner — generic LangGraph ReAct agent runner.
Reusable base for all Atlas OS agents. No domain knowledge here.
"""
import json
import os
from typing import Any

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

    @staticmethod
    def _make_config(agent_name: str, client_id: str) -> RunnableConfig:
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
        if text.startswith("```"):
            lines = text.splitlines()
            end = -1 if lines[-1].strip() == "```" else len(lines)
            text = "\n".join(lines[1:end])
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Agent did not return valid JSON: {exc}\n\nRaw output:\n{text}"
            ) from exc
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/lib/test_runner.py -v
```

Expected: `11 passed`

- [ ] **Step 5: Commit**

```bash
git add lib/runner.py tests/lib/test_runner.py
git commit -m "feat: add AgentRunner base class with LangGraph + LangSmith"
```

---

## Task 4: SEO Brief Tools

**Files:**
- Create: `agents/seo_brief/tools.py`
- Test: `tests/agents/seo_brief/test_tools.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/agents/seo_brief/test_tools.py`:

```python
from unittest.mock import MagicMock, patch

import pytest

import agents.seo_brief.tools as tools_module
from agents.seo_brief.tools import (
    create_asana_task,
    get_keyword_overview,
    get_related_keywords,
)


def _mock_response(text: str) -> MagicMock:
    mock = MagicMock()
    mock.text = text
    mock.raise_for_status = MagicMock()
    return mock


class TestGetKeywordOverview:
    def test_parses_semrush_response(self, monkeypatch):
        monkeypatch.setattr(tools_module, "SEMRUSH_API_KEY", "test_key")
        mock_resp = _mock_response(
            "Keyword;Volume;KD;CPC\npersonal injury lawyer;1000;45;12.50"
        )
        with patch("agents.seo_brief.tools.requests.get", return_value=mock_resp):
            result = get_keyword_overview.invoke(
                {"keywords": ["personal injury lawyer"], "database": "us"}
            )
        assert result["keywords"][0] == {
            "keyword": "personal injury lawyer",
            "volume": 1000,
            "difficulty": 45,
            "cpc": 12.5,
        }

    def test_empty_data_rows_returns_empty_list(self, monkeypatch):
        monkeypatch.setattr(tools_module, "SEMRUSH_API_KEY", "test_key")
        mock_resp = _mock_response("Keyword;Volume;KD;CPC")
        with patch("agents.seo_brief.tools.requests.get", return_value=mock_resp):
            result = get_keyword_overview.invoke(
                {"keywords": ["kw"], "database": "us"}
            )
        assert result["keywords"] == []

    def test_raises_when_api_key_missing(self, monkeypatch):
        monkeypatch.setattr(tools_module, "SEMRUSH_API_KEY", "")
        with pytest.raises(EnvironmentError, match="SEMRUSH_API_KEY"):
            get_keyword_overview.invoke({"keywords": ["test"], "database": "us"})


class TestGetRelatedKeywords:
    def test_parses_related_keywords(self, monkeypatch):
        monkeypatch.setattr(tools_module, "SEMRUSH_API_KEY", "test_key")
        mock_resp = _mock_response("Keyword;Volume;KD\ninjury attorney;500;40")
        with patch("agents.seo_brief.tools.requests.get", return_value=mock_resp):
            result = get_related_keywords.invoke(
                {"seed_keyword": "injury lawyer", "database": "us", "limit": 20}
            )
        assert result["related_keywords"][0] == {
            "keyword": "injury attorney",
            "volume": 500,
            "difficulty": 40,
        }

    def test_raises_when_api_key_missing(self, monkeypatch):
        monkeypatch.setattr(tools_module, "SEMRUSH_API_KEY", "")
        with pytest.raises(EnvironmentError, match="SEMRUSH_API_KEY"):
            get_related_keywords.invoke(
                {"seed_keyword": "kw", "database": "us", "limit": 5}
            )


class TestCreateAsanaTask:
    def test_returns_task_gid(self, monkeypatch):
        monkeypatch.setattr(tools_module, "ASANA_ACCESS_TOKEN", "token")
        monkeypatch.setattr(tools_module, "ASANA_PROJECT_GID", "proj123")
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"data": {"gid": "987654321"}}
        mock_resp.raise_for_status = MagicMock()
        with patch("agents.seo_brief.tools.requests.post", return_value=mock_resp):
            result = create_asana_task.invoke(
                {"name": "Test Task", "notes": "Notes here"}
            )
        assert result["task_gid"] == "987654321"

    def test_raises_when_token_missing(self, monkeypatch):
        monkeypatch.setattr(tools_module, "ASANA_ACCESS_TOKEN", "")
        with pytest.raises(EnvironmentError, match="ASANA_ACCESS_TOKEN"):
            create_asana_task.invoke({"name": "Task", "notes": "Notes"})

    def test_raises_when_project_gid_missing(self, monkeypatch):
        monkeypatch.setattr(tools_module, "ASANA_ACCESS_TOKEN", "token")
        monkeypatch.setattr(tools_module, "ASANA_PROJECT_GID", "")
        with pytest.raises(EnvironmentError, match="ASANA_PROJECT_GID"):
            create_asana_task.invoke({"name": "Task", "notes": "Notes"})
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/agents/seo_brief/test_tools.py -v
```

Expected: `ERROR` — `ModuleNotFoundError: No module named 'agents.seo_brief.tools'`

- [ ] **Step 3: Implement `agents/seo_brief/tools.py`**

```python
"""
LangChain tool definitions for the SEO Brief Agent.
Inner HTTP functions are @traceable for nested LangSmith spans.
"""
import os

import requests
from dotenv import load_dotenv
from langchain_core.tools import tool
from langsmith import traceable

load_dotenv()

SEMRUSH_API_KEY = os.getenv("SEMRUSH_API_KEY", "")
ASANA_ACCESS_TOKEN = os.getenv("ASANA_ACCESS_TOKEN", "")
ASANA_PROJECT_GID = os.getenv("ASANA_PROJECT_GID", "")


@traceable(name="semrush_keyword_overview", run_type="tool")
def _fetch_keyword_overview(keywords: list[str], database: str) -> dict:
    params = {
        "type": "phrase_these",
        "key": SEMRUSH_API_KEY,
        "phrase": ";".join(keywords[:100]),
        "database": database,
        "export_columns": "Ph,Nq,Kd,Cp",
        "display_limit": len(keywords),
    }
    resp = requests.get("https://api.semrush.com/", params=params, timeout=15)
    resp.raise_for_status()
    results = []
    for line in resp.text.strip().splitlines()[1:]:
        parts = line.split(";")
        if len(parts) >= 4:
            results.append({
                "keyword": parts[0],
                "volume": _safe_int(parts[1]),
                "difficulty": _safe_int(parts[2]),
                "cpc": _safe_float(parts[3]),
            })
    return {"keywords": results}


@traceable(name="semrush_related_keywords", run_type="tool")
def _fetch_related_keywords(seed_keyword: str, database: str, limit: int) -> dict:
    params = {
        "type": "phrase_related",
        "key": SEMRUSH_API_KEY,
        "phrase": seed_keyword,
        "database": database,
        "export_columns": "Ph,Nq,Kd",
        "display_limit": limit,
    }
    resp = requests.get("https://api.semrush.com/", params=params, timeout=15)
    resp.raise_for_status()
    results = []
    for line in resp.text.strip().splitlines()[1:]:
        parts = line.split(";")
        if len(parts) >= 3:
            results.append({
                "keyword": parts[0],
                "volume": _safe_int(parts[1]),
                "difficulty": _safe_int(parts[2]),
            })
    return {"related_keywords": results}


@traceable(name="asana_create_task", run_type="tool")
def _post_asana_task(name: str, notes: str) -> dict:
    resp = requests.post(
        "https://app.asana.com/api/1.0/tasks",
        json={"data": {"name": name, "notes": notes, "projects": [ASANA_PROJECT_GID]}},
        headers={"Authorization": f"Bearer {ASANA_ACCESS_TOKEN}"},
        timeout=15,
    )
    resp.raise_for_status()
    return {"task_gid": resp.json()["data"]["gid"]}


@tool
def get_keyword_overview(keywords: list[str], database: str = "us") -> dict:
    """
    Fetch SEMrush metrics (volume, keyword difficulty, CPC) for a list of keywords.

    Args:
        keywords: List of keywords to look up (max 100).
        database: SEMrush regional database code, e.g. 'us', 'uk', 'au'.
    """
    if not SEMRUSH_API_KEY:
        raise EnvironmentError("SEMRUSH_API_KEY is not set")
    return _fetch_keyword_overview(keywords, database)


@tool
def get_related_keywords(seed_keyword: str, database: str = "us", limit: int = 20) -> dict:
    """
    Expand a seed keyword into a related-phrase cluster using SEMrush.

    Args:
        seed_keyword: The primary keyword to expand.
        database: SEMrush regional database code.
        limit: Max related keywords to return.
    """
    if not SEMRUSH_API_KEY:
        raise EnvironmentError("SEMRUSH_API_KEY is not set")
    return _fetch_related_keywords(seed_keyword, database, limit)


@tool
def create_asana_task(name: str, notes: str) -> dict:
    """
    Create a task in the configured Asana project and return its GID.

    Args:
        name: Task name / title.
        notes: Full task description / brief content.
    """
    if not ASANA_ACCESS_TOKEN:
        raise EnvironmentError("ASANA_ACCESS_TOKEN is not set")
    if not ASANA_PROJECT_GID:
        raise EnvironmentError("ASANA_PROJECT_GID is not set")
    return _post_asana_task(name, notes)


TOOLS = [get_keyword_overview, get_related_keywords, create_asana_task]


def _safe_int(val: str) -> int | None:
    try:
        return int(val)
    except (ValueError, TypeError):
        return None


def _safe_float(val: str) -> float | None:
    try:
        return float(val)
    except (ValueError, TypeError):
        return None
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/agents/seo_brief/test_tools.py -v
```

Expected: `8 passed`

- [ ] **Step 5: Commit**

```bash
git add agents/seo_brief/tools.py tests/agents/seo_brief/test_tools.py
git commit -m "feat: add SEO Brief tools (SEMrush + Asana) with LangSmith tracing"
```

---

## Task 5: SEO Brief Agent

**Files:**
- Create: `agents/seo_brief/agent.py`
- Test: `tests/agents/seo_brief/test_agent.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/agents/seo_brief/test_agent.py`:

```python
import pytest
from unittest.mock import AsyncMock, patch

from agents.seo_brief.agent import run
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/agents/seo_brief/test_agent.py -v
```

Expected: `ERROR` — `ModuleNotFoundError: No module named 'agents.seo_brief.agent'`

- [ ] **Step 3: Implement `agents/seo_brief/agent.py`**

```python
"""
SEO Brief Agent — LangGraph implementation.
Input:  SEOBriefRequest (keyword_cluster, geo, competitors, client_id)
Output: SEOBrief — validated Pydantic model, Asana task created.
"""
import json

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


async def run(request: SEOBriefRequest) -> SEOBrief:
    user_message = (
        f"Keyword cluster: {json.dumps(request.keyword_cluster)}\n"
        f"Target geography: {request.geo}\n"
        f"Competitor domains: {json.dumps(request.competitors)}"
    )
    result = await _runner.run(user_message, request.client_id)
    return SEOBrief(**result)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/agents/seo_brief/test_agent.py -v
```

Expected: `3 passed`

- [ ] **Step 5: Commit**

```bash
git add agents/seo_brief/agent.py tests/agents/seo_brief/test_agent.py
git commit -m "feat: add SEO Brief agent with LangGraph ReAct loop"
```

---

## Task 6: FastAPI App + Route

**Files:**
- Create: `api/main.py`, `api/routes/seo_brief.py`
- Test: `tests/api/test_seo_brief_route.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/api/test_seo_brief_route.py`:

```python
from unittest.mock import AsyncMock, patch

import requests as req_lib
from fastapi.testclient import TestClient

from agents.seo_brief.schema import SEOBrief
from api.main import app

client = TestClient(app)

VALID_BRIEF = SEOBrief(
    title="Best Personal Injury Lawyer",
    meta_description="Find the best personal injury lawyer near you.",
    target_keyword="personal injury lawyer",
    cluster_keywords=["injury attorney"],
    h1="Top Personal Injury Lawyers",
    h2_headings=["How to Choose"],
    internal_link_suggestions=["/contact"],
    word_count_target=1500,
    brief_outline="This covers injury law. It explains the process. It discusses costs.",
    confidence_score=0.9,
    asana_task_id="12345",
)

VALID_REQUEST = {
    "keyword_cluster": ["personal injury lawyer"],
    "geo": "us",
    "competitors": ["example.com"],
}


def test_post_seo_brief_success():
    with patch(
        "api.routes.seo_brief.agent.run",
        new_callable=AsyncMock,
        return_value=VALID_BRIEF,
    ):
        response = client.post("/seo-brief", json=VALID_REQUEST)
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Best Personal Injury Lawyer"
    assert data["asana_task_id"] == "12345"


def test_post_seo_brief_missing_required_fields_returns_422():
    response = client.post("/seo-brief", json={"geo": "us"})
    assert response.status_code == 422


def test_post_seo_brief_agent_parse_failure_returns_500():
    with patch(
        "api.routes.seo_brief.agent.run",
        new_callable=AsyncMock,
        side_effect=ValueError("Agent did not return valid JSON"),
    ):
        response = client.post("/seo-brief", json=VALID_REQUEST)
    assert response.status_code == 500
    assert "valid JSON" in response.json()["detail"]


def test_post_seo_brief_upstream_api_failure_returns_502():
    with patch(
        "api.routes.seo_brief.agent.run",
        new_callable=AsyncMock,
        side_effect=req_lib.HTTPError("SEMrush 429 Too Many Requests"),
    ):
        response = client.post("/seo-brief", json=VALID_REQUEST)
    assert response.status_code == 502
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/api/test_seo_brief_route.py -v
```

Expected: `ERROR` — `ModuleNotFoundError: No module named 'api.main'`

- [ ] **Step 3: Implement `api/routes/seo_brief.py`**

```python
from fastapi import APIRouter

import agents.seo_brief.agent as agent
from agents.seo_brief.schema import SEOBrief, SEOBriefRequest

router = APIRouter()


@router.post("/seo-brief", response_model=SEOBrief)
async def create_seo_brief(request: SEOBriefRequest) -> SEOBrief:
    return await agent.run(request)
```

- [ ] **Step 4: Implement `api/main.py`**

```python
import requests
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from api.routes import seo_brief

app = FastAPI(title="Atlas OS", version="0.1.0")
app.include_router(seo_brief.router)


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=500, content={"detail": str(exc)})


@app.exception_handler(requests.HTTPError)
async def http_error_handler(request: Request, exc: requests.HTTPError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(exc)})
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
pytest tests/api/test_seo_brief_route.py -v
```

Expected: `4 passed`

- [ ] **Step 6: Run full test suite**

```bash
pytest tests/ -v
```

Expected: all tests pass (currently: 5 schema + 11 runner + 8 tools + 3 agent + 4 api = 31 passed)

- [ ] **Step 7: Commit**

```bash
git add api/main.py api/routes/seo_brief.py tests/api/test_seo_brief_route.py
git commit -m "feat: add FastAPI app with POST /seo-brief endpoint"
```

---

## Task 7: Entry Point

**Files:**
- Create: `run.py`

- [ ] **Step 1: Create `run.py`**

```python
import uvicorn

if __name__ == "__main__":
    uvicorn.run("api.main:app", host="0.0.0.0", port=8000, reload=True)
```

- [ ] **Step 2: Verify the server starts (requires a real `.env`)**

Copy `.env.example` to `.env` and fill in real values, then:

```bash
python run.py
```

Expected output:
```
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
INFO:     Started reloader process
INFO:     Started server process
INFO:     Waiting for application startup.
INFO:     Application startup complete.
```

- [ ] **Step 3: Verify the OpenAPI docs load**

Open `http://localhost:8000/docs` in a browser.
Expected: Swagger UI with `POST /seo-brief` endpoint visible.

- [ ] **Step 4: Commit**

```bash
git add run.py
git commit -m "feat: add uvicorn entrypoint"
```

---

## Self-Review Checklist

**Spec coverage:**
- [x] `AgentRunner` base class → Task 3
- [x] `SEOBriefRequest` + `SEOBrief` schemas → Task 2
- [x] Tools: `get_keyword_overview`, `get_related_keywords`, `create_asana_task` → Task 4
- [x] `@traceable` on inner HTTP functions → Task 4
- [x] `agent.py` with module-level `_runner` + `async run()` → Task 5
- [x] System prompt with 6-step instructions → Task 5
- [x] `AgentRunner._make_config` with LangSmith tags/metadata → Task 3
- [x] FastAPI app + `POST /seo-brief` → Task 6
- [x] `ValueError` → 500 + `HTTPError` → 502 exception handlers → Task 6
- [x] `.env.example` with all required vars → Task 1
- [x] `run.py` uvicorn entrypoint → Task 7
- [x] No custom token logger anywhere (LangSmith only) → confirmed absent

**Type consistency:**
- `AgentRunner._make_config` returns `RunnableConfig` → passed directly to `graph.ainvoke(config=...)` ✓
- `agent._runner` patched as `agents.seo_brief.agent._runner` in tests ✓
- `agent.run` patched as `api.routes.seo_brief.agent.run` in API tests ✓
- `TOOLS` list defined in `tools.py`, imported in `agent.py` ✓
