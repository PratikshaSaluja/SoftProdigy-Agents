# SEO Brief Agent — Design Spec

**Date:** 2026-04-02
**Status:** Approved
**Scope:** Greenfield rebuild of the SEO Brief Agent on LangGraph + LangSmith, delivered as a FastAPI HTTP service.

---

## 1. Goals

- Clean, well-designed foundation for the SEO Brief Agent that scales to the full Atlas OS (16 engines).
- No custom token tracking — LangSmith handles observability.
- Single HTTP endpoint consumed by n8n, GoHighLevel, or any HTTP client.
- `AgentRunner` base class reusable by all future agents with zero modification.

## 2. Stack

| Concern | Choice |
|---|---|
| Agent framework | LangGraph `create_react_agent` |
| LLM | `langchain-anthropic` (Claude via Anthropic API) |
| Tracing / observability | LangSmith (automatic via env vars) |
| API | FastAPI + uvicorn |
| Data validation | Pydantic v2 |
| External APIs | SEMrush, Asana |
| Token tracking | LangSmith (no custom DB) |

---

## 3. Project Structure

```
atlas_os/
├── agents/
│   └── seo_brief/
│       ├── __init__.py
│       ├── agent.py       # system prompt + LangGraph graph assembly + run()
│       ├── tools.py       # @tool functions: SEMrush + Asana
│       └── schema.py      # SEOBriefRequest (input) + SEOBrief (output)
├── lib/
│   ├── __init__.py
│   └── runner.py          # AgentRunner base — reusable across all agents
├── api/
│   ├── main.py            # FastAPI app init, exception handlers
│   └── routes/
│       └── seo_brief.py   # POST /seo-brief
├── run.py                 # uvicorn entrypoint
├── .env.example
└── requirements.txt
```

---

## 4. Data Models (`agents/seo_brief/schema.py`)

### Input — `SEOBriefRequest`

```python
class SEOBriefRequest(BaseModel):
    keyword_cluster: list[str]   # primary + supporting keywords
    geo: str = "us"              # SEMrush database code (us, uk, au, ...)
    competitors: list[str]       # competitor domains to benchmark
    client_id: str = "default"   # propagated as LangSmith metadata tag
```

### Output — `SEOBrief`

```python
class SEOBrief(BaseModel):
    title: str
    meta_description: str          # max 160 chars (Field(max_length=160))
    target_keyword: str
    cluster_keywords: list[str]
    h1: str
    h2_headings: list[str]
    internal_link_suggestions: list[str]
    word_count_target: int
    brief_outline: str             # 3–5 sentence content outline
    confidence_score: float        # Field(ge=0.0, le=1.0)
    asana_task_id: str
```

---

## 5. `AgentRunner` Base Class (`lib/runner.py`)

Generic, agent-agnostic graph runner. All future agents use this unchanged.

### Responsibilities
- Instantiate `ChatAnthropic` + `create_react_agent` once at startup.
- Expose `async def run(user_message, client_id) -> dict` — returns parsed JSON dict.
- Build `RunnableConfig` with `run_name`, `tags`, and `metadata` for LangSmith.
- Parse the final AIMessage into JSON (strip markdown fences if present).
- Raise `ValueError` if the agent output is not valid JSON.

### Private helpers
- `_extract_last_text(messages)` — finds the last `AIMessage`, extracts text content.
- `_parse_json(text)` — strips triple-backtick fences, calls `json.loads`.
- `_make_config(agent_name, client_id)` — returns `RunnableConfig`.

### What it does NOT do
- No token counting or database writes.
- No knowledge of any specific agent's schema or domain.

---

## 6. SEO Brief Agent (`agents/seo_brief/`)

### `tools.py` — Three `@tool` functions

| Tool | Purpose | Upstream |
|---|---|---|
| `get_keyword_overview(keywords, database)` | Volume, difficulty, CPC for a keyword list | SEMrush `phrase_these` |
| `get_related_keywords(seed_keyword, database, limit)` | Expand cluster with related phrases | SEMrush `phrase_related` |
| `create_asana_task(name, notes)` | Create task in configured Asana project | Asana REST API |

Inner HTTP functions decorated with `@traceable` for nested LangSmith spans.

### `agent.py` — Graph assembly + entry point

- Instantiates `AgentRunner` once at module load (model, system prompt, tools).
- Exposes `async def run(request: SEOBriefRequest) -> SEOBrief`.
- Builds `user_message` string from `request` fields.
- Calls `await runner.run(user_message, request.client_id)`.
- Validates dict result into `SEOBrief(**result)`.

### System prompt (summary)
Instructs the agent to:
1. Call `get_keyword_overview` for all provided keywords.
2. Call `get_related_keywords` on the top primary keyword.
3. Select best primary keyword by volume-to-difficulty ratio.
4. Draft the brief (title, meta, H1, H2s, internal links, word count, outline).
5. Call `create_asana_task`.
6. Return a single valid JSON object matching the `SEOBrief` schema. No prose outside JSON.

---

## 7. API Layer (`api/`)

### `api/main.py`
- Creates `FastAPI(title="Atlas OS", version="0.1.0")`.
- Mounts `seo_brief` router.
- Global exception handlers:
  - `ValueError` → HTTP 500 (agent parse failure)
  - `requests.HTTPError` → HTTP 502 (upstream SEMrush/Asana failure)

### `api/routes/seo_brief.py`
```
POST /seo-brief
  Body:     SEOBriefRequest
  Response: SEOBrief (200)
  Errors:   422 validation | 502 upstream | 500 agent parse
```
Route handler is `async`. Calls `await agent.run(request)`, returns `SEOBrief` directly. No business logic in the route.

### `run.py`
```python
uvicorn.run("api.main:app", host="0.0.0.0", port=8000, reload=True)
```

---

## 8. Environment Variables (`.env.example`)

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

---

## 9. Data Flow (End-to-End)

```
Client
  └─ POST /seo-brief (SEOBriefRequest)
       └─ api/routes/seo_brief.py
            └─ agents/seo_brief/agent.run(request)
                 └─ lib/runner.AgentRunner.run(user_message, client_id)
                      └─ LangGraph ReAct loop
                           ├─ get_keyword_overview  → SEMrush API
                           ├─ get_related_keywords  → SEMrush API
                           └─ create_asana_task     → Asana API
                      └─ parse JSON → SEOBrief
                 └─ return SEOBrief
       └─ HTTP 200 SEOBrief JSON
LangSmith: traces full run + nested tool spans automatically
```

---

## 10. Out of Scope (this spec)

- Token tier enforcement (Month 2+)
- Auto-publish hooks
- GoHighLevel integration
- Lawyer Profile Agent, Margin Insight Agent
- Authentication on the API
