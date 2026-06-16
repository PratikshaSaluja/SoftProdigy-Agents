# Atlas OS — Operations Brain Design Spec

**Date:** 2026-04-10
**Branch:** feature/operations-brain
**Status:** Approved for implementation

---

## Goal

Build the core operational layer of Atlas OS: a system that acts as an extension of the operator. The operator captures context via the web app (voice note upload, Loom link, or text). The system understands that input, stores it in client memory, reasons about what actions are needed, and pushes execution directly into connected tools — without friction.

This is not a reporting layer. It runs the business.

---

## Scope

This spec covers:

1. Operator capture UI (Angular) — primary in-app capture, approvals, and notifications
2. Capture pipeline — voice, Loom, text input processing
3. Operations Brain agent — reasoning and action proposal
4. Client memory layer — Firestore + Pinecone persistence
5. Execution bridge — pushing actions to integrations
6. FE role — capture, management, configuration, and reporting

Out of scope for this spec: individual integration implementations (SEMrush, Canva, Google Ads), C-level reports, multi-user access.

---

## Architecture Overview

Single backend (FastAPI), one primary client (Angular FE). The backend owns all intelligence. The app calls the same endpoints for capture, memory, and actions.

```
Operator
   │
   └── Angular FE
         capture (text / voice / Loom) · approvals · setup · dashboards
               │
               ▼
         Atlas OS Backend (FastAPI)
               │
     ┌─────────┴──────────┐
     │   Operations Brain  │
     │   (Claude)          │
     └─────────┬──────────┘
               │
     ┌─────────┴──────────────────────────┐
     │         Memory Layer               │
     │  Firestore (source of truth)       │
     │  Pinecone (semantic search)        │
     └─────────┬──────────────────────────┘
               │
     ┌─────────┴──────────────────────────┐
     │         Execution Bridge            │
     │  Asana · Google Docs · Sheets      │
     │  Calendar · SEMrush · Canva        │
     └────────────────────────────────────┘
```

---

## 1. Operator capture (web app)

### Role

Primary interface for the operator. Handles input capture, action approvals, and system notifications inside authenticated admin routes.

### Surfaces (conceptual)

- **Capture** — paste text, attach audio, or paste a Loom URL (same pipeline as API contract below).
- **Actions** — review proposed actions with approve / review / skip (interactive UI, not a separate chat product).
- **Briefing** — scheduled or on-demand summary of clients at risk, work in motion, and surfaced patterns.
- **Per-client activity** — memory timeline and action log on each client profile.

### Input types

**Text** — operator enters or pastes text in the capture form.

**Voice note** — operator uploads an audio file; backend transcribes via OpenAI Whisper and runs the capture pipeline on the transcript.

**Loom link** — operator pastes a Loom URL; backend fetches transcript and runs the capture pipeline.

All three inputs enter the same pipeline after normalization.

### Interactive components (UI)

After the Operations Brain proposes actions, the UI shows a structured card:

```
📋 Proposed Actions — Goldwater-Thompson

→ Move content approval deadline by 5 days (Asana)
→ Add travel note to client memory

[✅ Approve All]  [✏️ Review]  [✖️ Skip]
```

- **Approve All** — executes all proposed actions immediately
- **Review** — walks through each action with per-action approve/skip
- **Skip** — dismisses without executing, logs the decision

### Daily briefing

Auto-generated or on-demand summary, surfaced on the briefing route (visual cards instead of a separate messaging surface):

```
📅 Monday, April 14

Clients needing attention (2)
→ Goldwater-Thompson — content deadline at risk
→ Client B — no update in 14 days

In motion (5 tasks across 3 clients)

Patterns surfaced
→ 3 clients have missed approval windows this month
```

---

## 2. Capture Pipeline

### Responsibility

Receives raw input (transcript or text), extracts structured meaning, and hands off to the Operations Brain.

### Steps

1. **Receive** — text, audio file, or Loom URL arrives from the web client (or authenticated API)
2. **Transcribe** (if audio) — OpenAI Whisper API, `whisper-1` model
3. **Fetch transcript** (if Loom) — Loom API `GET /oembed` + transcript endpoint
4. **Extract** — Operations Brain identifies entities and intent (see Section 3)
5. **Store** — write memories to Firestore, embed and upsert to Pinecone
6. **Propose** — return structured action proposals to the client

### FastAPI Endpoint

```
POST /capture
Body: {
  text: string | null,
  audio_url: string | null,
  loom_url: string | null,
  client_id: string | null   ← null = system infers from content
}
Response: {
  transcript: string,
  entities: ExtractedEntities,
  memories_written: int,
  proposed_actions: ProposedAction[]
}
```

### ExtractedEntities Schema

```python
class ExtractedEntities(BaseModel):
    clients_mentioned: list[str]       # matched to client slugs
    people_mentioned: list[str]        # team members, contacts
    decisions_made: list[str]          # explicit decisions stated
    problems_identified: list[str]     # issues flagged
    actions_implied: list[str]         # things that should happen
    priority_level: Literal["low", "normal", "high", "urgent"]
    tags: list[str]                    # e.g. ["deadline", "travel", "approval"]
```

---

## 3. Operations Brain Agent

### Responsibility

The core reasoning layer. Takes extracted entities + client memory context and decides:
- What this input means in the context of what is already known
- What actions should be taken
- What should be stored as a memory

### System Prompt (summary)

The Operations Brain is given:
- The raw transcript
- The extracted entities
- The client profile(s) for clients mentioned
- The top 10 semantically relevant memories for those clients (from Pinecone)
- The last 5 proposed/approved action sets for context continuity

It reasons across all of this and returns structured output — not free text.

### Output Schema

```python
class OperationsBrainOutput(BaseModel):
    summary: str                        # 1-2 sentence plain English summary
    memories_to_write: list[MemoryWrite]
    proposed_actions: list[ProposedAction]
    alerts: list[str]                   # patterns or risks to flag

class MemoryWrite(BaseModel):
    client_id: str
    type: Literal["insight", "decision", "problem", "milestone", "context"]
    content: str
    tags: list[str]

class ProposedAction(BaseModel):
    description: str                    # plain English label in the UI
    integration: Literal["asana", "google_docs", "sheets", "calendar", "slack"]
    action_type: str                    # e.g. "create_task", "create_doc", "post_message"
    payload: dict                       # integration-specific params
    confidence: float                   # 0.0–1.0; below 0.6 = show ⚠️
```

### Context Retrieval

Before calling Claude, the system assembles context in this order:

1. Client profile from Firestore (`clients/{client_id}`)
2. Top 10 memories by semantic similarity from Pinecone (filtered by `client_id`)
3. Full memory documents fetched from Firestore by ID
4. Last 5 approved action sets for this client

Total context passed to Claude is capped at 8,000 tokens to stay within reliable reasoning range.

---

## 4. Client Memory Layer

### Firestore Schema

```
clients/{client_id}
  ├── name: string
  ├── slug: string                      ← URL-safe identifier / routing
  ├── industry: string
  ├── status: "active" | "at-risk" | "churned"
  ├── account_manager: string
  ├── contract_value: number
  ├── authorized_users: [uid]           ← operator UID only for now
  └── integrations: {
        asana_project_id: string,
        google_ads_customer_id: string,
        gsc_site_url: string,
        gbp_location_id: string,
        semrush_project_id: string,
        callrail_account_id: string,
        google_drive_folder_id: string,
        google_calendar_id: string,
        canva_brand_kit_id: string
      }

clients/{client_id}/memories/{memory_id}
  ├── type: "insight" | "decision" | "problem" | "milestone" | "context"
  ├── content: string
  ├── agent_id: string                  ← "operations_brain" | "seo_brief" | etc.
  ├── tags: list[string]
  ├── source: "chat" | "agent_run" | "manual"
  └── created_at: timestamp

action_log/{log_id}
  ├── client_id: string
  ├── capture_text: string              ← original transcript
  ├── proposed_actions: list[ProposedAction]
  ├── status: "pending" | "approved" | "skipped" | "partial"
  ├── approved_actions: list[string]    ← action descriptions approved
  ├── executed_at: timestamp | null
  └── created_at: timestamp
```

### Pinecone Schema

- **Index name:** `atlas-os-memories`
- **Dimensions:** 1536 (OpenAI `text-embedding-3-small`)
- **Metric:** cosine
- **Metadata per vector:**
  ```json
  {
    "firestore_id": "abc123",
    "client_id": "goldwater-thompson",
    "agent_id": "operations_brain",
    "memory_type": "insight",
    "tags": ["deadline", "approval"],
    "created_at": "2026-04-10T08:00:00Z"
  }
  ```

**Write path:** Memory written to Firestore → Cloud Function triggers → content embedded via OpenAI → vector upserted to Pinecone with metadata

**Read path:** Question embedded → Pinecone query with `filter: { client_id }` → top K IDs → Firestore batch fetch → full documents returned

---

## 5. Execution Bridge

### Responsibility

Receives a `ProposedAction` with integration + action_type + payload, executes it, and returns a result. One executor per integration.

### Interface

```python
class ExecutionBridge:
    async def execute(self, action: ProposedAction, client_id: str) -> ExecutionResult:
        ...

class ExecutionResult(BaseModel):
    success: bool
    action_description: str
    output_url: str | None             ← link to created Asana task, Doc, etc.
    error: str | None
```

### Integration Executors — Priority Order

| Integration | Action Types | Week |
|---|---|---|
| **Asana** | `create_task`, `update_task`, `assign_task` | Week 2 (already built, wire in) |
| **Google Docs** | `create_doc`, `append_to_doc` | Week 2 |
| **Google Sheets** | `append_row`, `update_cell` | Week 2 (already built) |
| **Google Calendar** | `create_event`, `update_event` | Week 3 |
| **SEMrush** | `get_rankings`, `get_keyword_data` | Week 4 |
| **Canva** | `create_design`, `use_template` | Week 4 |

Each executor reads the client's integration credentials from `clients/{client_id}/integrations` before making API calls.

---

## 6. FE Role (Angular)

The FE is the operator surface for capture, management, and reporting.

### FE Responsibilities

| Route | Purpose |
|---|---|
| `/admin/capture` | Text, audio upload, Loom URL → `/capture` |
| `/admin/clients` | Create/edit client profiles, link integrations |
| `/admin/clients/:id` | Client detail — memory timeline, action log |
| `/admin/clients/:id/integrations` | OAuth flows for Google, Asana, Canva, etc. |
| `/admin/briefing` | Morning briefing dashboard |
| `/admin/reports` | SEMrush, Ads, GSC, C-level output |
| `/admin/agents` | Agent catalog (existing) |
| `/admin/chats` | Chat interface (existing) |

### New FE Modules Needed

1. **Capture module** — intake UI wired to `POST /capture` and proposal approval flows
2. **Clients module** — `domains/admin/modules/clients/`
   - Client list, create/edit form, integration settings
   - Memory timeline view (chronological + searchable)
   - Action log view

3. **Briefing module** — `domains/admin/modules/briefing/`
   - Cards for at-risk clients, in-motion tasks, surfaced patterns

4. **Reports module** — `domains/admin/modules/reports/`
   - Placeholder shell now, populated as integrations are built

---

## 7. New Backend Structure

```
AtlasOS_BE/
├── agents/
│   ├── operations_brain/
│   │   ├── agent.py          ← system prompt + extraction logic
│   │   └── tools.py          ← memory read/write, entity extraction
│   ├── asana/                ← existing
│   ├── sheets/               ← existing
│   └── seo_brief/            ← existing
├── api/
│   └── routes/
│       ├── capture.py        ← POST /capture
│       ├── clients.py        ← CRUD for client profiles
│       ├── memories.py       ← memory read/search endpoints
│       ├── actions.py        ← action log + execution trigger
│       └── chat.py           ← existing
├── lib/
│   ├── capture_pipeline.py   ← transcribe + extract + store
│   ├── execution_bridge.py   ← routes actions to integrations
│   ├── memory_service.py     ← Firestore + Pinecone read/write
│   ├── pinecone_client.py    ← Pinecone singleton
│   ├── whisper.py            ← OpenAI audio transcription
│   └── loom.py               ← Loom transcript fetch
```

---

## 8. Error Handling

- **Transcription fails** → UI message: couldn't transcribe; retry or paste as text
- **Loom transcript unavailable** → instructions to enable transcript in Loom settings
- **Operations Brain produces no actions** → summary only, no action buttons
- **Integration execution fails** → logged to `action_log`, UI shows error detail and retry option
- **Pinecone unavailable** → falls back to Firestore tag-based search, logs degraded mode
- **Low confidence action (< 0.6)** → shown with ⚠️ in UI, requires explicit per-action approval rather than Approve All

---

## 9. Build Sequence

### Week 1 — Foundation
- Client Memory Layer: Firestore schema, `clients` collection, `memories` subcollection
- `memory_service.py`: write memory, read by client, embed + upsert to Pinecone
- `pinecone_client.py`: singleton, index setup
- Cloud Function: Firestore trigger → embed → Pinecone upsert
- FE: Clients module — create/edit client profile, basic integration fields
- FastAPI: `POST /clients`, `GET /clients`, `GET /clients/:id`

### Week 2 — Capture live
- `capture_pipeline.py`: text/audio/Loom → transcript → extract entities
- `whisper.py`: OpenAI Whisper transcription
- `loom.py`: Loom transcript fetch
- `agents/operations_brain/`: system prompt, entity extraction, memory + action output
- `POST /capture` endpoint
- FE: capture flow + proposal approval UI
- Execution bridge: Asana (existing agent) + Google Docs wired in
- **End of Week 2 milestone:** Submit capture in the web app → Asana task created

### Week 3 — Full loop + Google Suite
- Google Calendar executor
- Google Sheets executor (existing agent wired in)
- FE: Memory timeline view, action log view
- `POST /actions/:id/approve`, `POST /actions/:id/skip`

### Week 4 — Proactive Intelligence
- Daily briefing job (scheduler or Cloud Scheduler → API) feeding briefing UI
- Pattern detection: Operations Brain run on schedule, surfaces recurring themes
- Alert surfaces in briefing / notifications
- FE: Briefing module (visual dashboard)
- SEMrush executor (initial — rankings + keyword data)

---

## Success Criteria

**Week 2:** Operator uploads voice or pastes text in the app → system transcribes → writes to client memory → proposes Asana tasks → operator approves → tasks appear in Asana. End-to-end loop under 30 seconds.

**Week 4:** Operator opens the briefing view each morning to a summary that reflects what's in motion, what's at risk, and what patterns the system has surfaced — without having to dig through threads.
