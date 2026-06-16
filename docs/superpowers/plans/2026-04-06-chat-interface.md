# Chat Interface Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Claude-like multi-agent chat interface with persistent Firestore conversation history, SSE streaming, markdown/JSON rendering, and voice input.

**Architecture:** FastAPI exposes chat routes protected by the `get_current_user` dependency from Plan 1. A `ChatRepo` class handles all Firestore reads and writes. An `AgentRunner` extended with conversation history supports agent chaining. The Angular frontend adds three services (chat HTTP, stream, speech) and six components assembled into a `ChatLayout` that replaces the existing stub chat pages.

**Tech Stack:** Python `google-cloud-firestore`, FastAPI SSE, Angular 21 signals, `ngx-markdown`, Web Speech API.

**Prerequisite:** Plan 1 (Firebase Auth) must be complete. `get_current_user` must exist at `api/dependencies.py`.

---

## File Map

### Backend
| Action | Path |
|--------|------|
| Modify | `AtlasOS_BE/requirements.txt` |
| Create | `AtlasOS_BE/lib/firestore.py` |
| Create | `AtlasOS_BE/lib/chat_models.py` |
| Create | `AtlasOS_BE/lib/chat_repo.py` |
| Create | `AtlasOS_BE/agents/registry.py` |
| Modify | `AtlasOS_BE/lib/runner.py` |
| Create | `AtlasOS_BE/api/routes/chat.py` |
| Modify | `AtlasOS_BE/api/main.py` |
| Create | `AtlasOS_BE/tests/test_chat_repo.py` |
| Create | `AtlasOS_BE/tests/test_chat_routes.py` |

### Frontend
| Action | Path |
|--------|------|
| Modify | `AtlasOS_FE/atlas-web/package.json` (via npm install) |
| Create | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/models/conversation.model.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/models/message.model.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/models/agent.model.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/chat.service.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/chat.service.spec.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/stream.service.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/stream.service.spec.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/speech.service.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/conversation-sidebar/conversation-sidebar.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/message-bubble/message-bubble.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/agent-selector/agent-selector.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/chat-input/chat-input.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/message-thread/message-thread.ts` |
| Create | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/chat-layout/chat-layout.ts` |
| Modify | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/features/new-chat.ts` |
| Modify | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/features/chat-history.ts` |
| Modify | `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/routes.ts` |

---

## Backend Tasks

### Task 1: Add Firestore dependency

**Files:**
- Modify: `AtlasOS_BE/requirements.txt`

- [ ] **Step 1: Add `google-cloud-firestore` to requirements**

Add to `AtlasOS_BE/requirements.txt`:

```
google-cloud-firestore>=2.16
```

- [ ] **Step 2: Install**

```bash
cd AtlasOS_BE
pip install "google-cloud-firestore>=2.16"
```

Expected: installs without errors.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_BE/requirements.txt
git commit -m "feat: add google-cloud-firestore dependency"
```

---

### Task 2: Create Firestore client and Pydantic models

**Files:**
- Create: `AtlasOS_BE/lib/firestore.py`
- Create: `AtlasOS_BE/lib/chat_models.py`

- [ ] **Step 1: Create `lib/firestore.py`**

Create `AtlasOS_BE/lib/firestore.py`:

```python
"""Singleton async Firestore client for Atlas OS."""
from google.cloud.firestore_v1.async_client import AsyncClient

_client: AsyncClient | None = None


def get_db() -> AsyncClient:
    """Return the module-level Firestore AsyncClient, creating it on first call."""
    global _client
    if _client is None:
        _client = AsyncClient()
    return _client
```

- [ ] **Step 2: Create `lib/chat_models.py`**

Create `AtlasOS_BE/lib/chat_models.py`:

```python
"""Pydantic models for the chat domain."""
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class Conversation(BaseModel):
    id: str
    user_id: str
    title: str
    created_at: datetime
    updated_at: datetime


class Message(BaseModel):
    id: str
    conversation_id: str
    role: str  # "user" | "assistant"
    content: str | dict[str, Any]
    agent_id: str | None
    created_at: datetime


class SendMessageRequest(BaseModel):
    content: str
    agent_id: str


class UpdateTitleRequest(BaseModel):
    title: str
```

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_BE/lib/firestore.py AtlasOS_BE/lib/chat_models.py
git commit -m "feat: add Firestore client singleton and chat Pydantic models"
```

---

### Task 3: Create `ChatRepo` and test it

**Files:**
- Create: `AtlasOS_BE/lib/chat_repo.py`
- Create: `AtlasOS_BE/tests/test_chat_repo.py`

- [ ] **Step 1: Write failing tests**

Create `AtlasOS_BE/tests/test_chat_repo.py`:

```python
"""Unit tests for ChatRepo — all Firestore calls are mocked."""
import pytest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from lib.chat_repo import ChatRepo


def _make_doc(doc_id: str, data: dict) -> MagicMock:
    """Helper: fake Firestore DocumentSnapshot."""
    doc = MagicMock()
    doc.id = doc_id
    doc.exists = True
    doc.to_dict.return_value = data
    return doc


def _make_query(*docs):
    """Helper: fake async Firestore query that yields docs."""
    async def _aiter(_):
        for doc in docs:
            yield doc
    query = MagicMock()
    query.stream = _aiter
    query.where.return_value = query
    query.order_by.return_value = query
    return query


@pytest.fixture
def mock_db():
    db = MagicMock()
    with patch("lib.chat_repo.get_db", return_value=db):
        yield db


@pytest.mark.asyncio
async def test_create_conversation(mock_db):
    doc_ref = AsyncMock()
    doc_ref.id = "conv-1"
    mock_db.collection.return_value.document.return_value = doc_ref

    repo = ChatRepo()
    result = await repo.create_conversation("user-1", "Test title")

    assert result["id"] == "conv-1"
    assert result["user_id"] == "user-1"
    assert result["title"] == "Test title"
    doc_ref.set.assert_awaited_once()


@pytest.mark.asyncio
async def test_list_conversations_returns_user_convs(mock_db):
    now = datetime.now(timezone.utc)
    doc = _make_doc("conv-1", {"user_id": "user-1", "title": "Hi", "created_at": now, "updated_at": now})
    query = _make_query(doc)
    mock_db.collection.return_value.where.return_value = query
    query.order_by.return_value = query

    repo = ChatRepo()
    result = await repo.list_conversations("user-1")

    assert len(result) == 1
    assert result[0]["id"] == "conv-1"


@pytest.mark.asyncio
async def test_get_conversation_not_found(mock_db):
    doc = MagicMock()
    doc.exists = False
    mock_db.collection.return_value.document.return_value.get = AsyncMock(return_value=doc)

    repo = ChatRepo()
    result = await repo.get_conversation("missing", "user-1")
    assert result is None


@pytest.mark.asyncio
async def test_get_conversation_wrong_user(mock_db):
    now = datetime.now(timezone.utc)
    doc = _make_doc("conv-1", {"user_id": "other-user", "title": "Hi", "created_at": now, "updated_at": now})
    mock_db.collection.return_value.document.return_value.get = AsyncMock(return_value=doc)

    repo = ChatRepo()
    result = await repo.get_conversation("conv-1", "user-1")
    assert result is None


@pytest.mark.asyncio
async def test_add_message(mock_db):
    doc_ref = AsyncMock()
    doc_ref.id = "msg-1"
    mock_db.collection.return_value.document.return_value = doc_ref

    repo = ChatRepo()
    result = await repo.add_message("conv-1", "user", "Hello", None)

    assert result["id"] == "msg-1"
    assert result["role"] == "user"
    assert result["content"] == "Hello"
    doc_ref.set.assert_awaited_once()
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd AtlasOS_BE
pytest tests/test_chat_repo.py -v
```

Expected: FAIL — `lib.chat_repo` does not exist.

- [ ] **Step 3: Create `lib/chat_repo.py`**

Create `AtlasOS_BE/lib/chat_repo.py`:

```python
"""Firestore CRUD operations for conversations and messages."""
from datetime import datetime, timezone
from typing import Any

from lib.firestore import get_db

_CONVERSATIONS = "conversations"
_MESSAGES = "messages"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _doc_to_dict(doc: Any) -> dict:
    data = doc.to_dict()
    data["id"] = doc.id
    return data


class ChatRepo:
    async def create_conversation(self, user_id: str, title: str) -> dict:
        db = get_db()
        doc_ref = db.collection(_CONVERSATIONS).document()
        now = _now()
        data: dict = {
            "user_id": user_id,
            "title": title,
            "created_at": now,
            "updated_at": now,
        }
        await doc_ref.set(data)
        return {"id": doc_ref.id, **data}

    async def list_conversations(self, user_id: str) -> list[dict]:
        db = get_db()
        query = (
            db.collection(_CONVERSATIONS)
            .where("user_id", "==", user_id)
            .order_by("updated_at", direction="DESCENDING")
        )
        return [_doc_to_dict(doc) async for doc in query.stream()]

    async def get_conversation(self, conversation_id: str, user_id: str) -> dict | None:
        db = get_db()
        doc = await db.collection(_CONVERSATIONS).document(conversation_id).get()
        if not doc.exists:
            return None
        data = doc.to_dict()
        if data.get("user_id") != user_id:
            return None
        return {"id": doc.id, **data}

    async def update_conversation(self, conversation_id: str, **fields: Any) -> None:
        db = get_db()
        await db.collection(_CONVERSATIONS).document(conversation_id).update(
            {**fields, "updated_at": _now()}
        )

    async def delete_conversation(self, conversation_id: str) -> None:
        db = get_db()
        # Delete all messages belonging to this conversation first
        query = db.collection(_MESSAGES).where("conversation_id", "==", conversation_id)
        async for doc in query.stream():
            await doc.reference.delete()
        await db.collection(_CONVERSATIONS).document(conversation_id).delete()

    async def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str | dict,
        agent_id: str | None,
    ) -> dict:
        db = get_db()
        doc_ref = db.collection(_MESSAGES).document()
        now = _now()
        data: dict = {
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "agent_id": agent_id,
            "created_at": now,
        }
        await doc_ref.set(data)
        return {"id": doc_ref.id, **data}

    async def list_messages(self, conversation_id: str) -> list[dict]:
        db = get_db()
        query = (
            db.collection(_MESSAGES)
            .where("conversation_id", "==", conversation_id)
            .order_by("created_at")
        )
        return [_doc_to_dict(doc) async for doc in query.stream()]
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd AtlasOS_BE
pytest tests/test_chat_repo.py -v
```

Expected: PASS (5 tests).

- [ ] **Step 5: Commit**

```bash
git add AtlasOS_BE/lib/chat_repo.py AtlasOS_BE/tests/test_chat_repo.py
git commit -m "feat: add ChatRepo with Firestore CRUD for conversations and messages"
```

---

### Task 4: Create agent registry

**Files:**
- Create: `AtlasOS_BE/agents/registry.py`

- [ ] **Step 1: Create `agents/registry.py`**

Create `AtlasOS_BE/agents/registry.py`:

```python
"""Registry of available Atlas OS agents.

Adding a new agent: add an entry to AGENTS and a branch in get_runner().
"""
from dataclasses import dataclass

from lib.runner import AgentRunner


@dataclass(frozen=True)
class AgentInfo:
    id: str
    name: str
    description: str


AGENTS: dict[str, AgentInfo] = {
    "seo_brief": AgentInfo(
        id="seo_brief",
        name="SEO Brief",
        description="Creates detailed SEO content briefs from keyword clusters.",
    ),
}


def get_runner(agent_id: str) -> AgentRunner | None:
    """Return an AgentRunner for the given agent_id, or None if unknown."""
    if agent_id == "seo_brief":
        from agents.seo_brief.agent import AGENT_NAME, SYSTEM_PROMPT
        from agents.seo_brief.tools import TOOLS

        return AgentRunner(
            agent_name=AGENT_NAME,
            system_prompt=SYSTEM_PROMPT,
            tools=TOOLS,
        )
    return None
```

- [ ] **Step 2: Verify import works**

```bash
cd AtlasOS_BE
python -c "from agents.registry import AGENTS, get_runner; print(list(AGENTS.keys()))"
```

Expected: `['seo_brief']`

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_BE/agents/registry.py
git commit -m "feat: add agent registry with SEO Brief entry"
```

---

### Task 5: Extend `AgentRunner` to accept conversation history

**Files:**
- Modify: `AtlasOS_BE/lib/runner.py`

- [ ] **Step 1: Add `history` parameter to `AgentRunner.stream()`**

In `AtlasOS_BE/lib/runner.py`, change the `stream()` method signature from:

```python
async def stream(
    self, user_message: str, client_id: str = "default"
) -> AsyncIterator[dict]:
```

to:

```python
async def stream(
    self,
    user_message: str,
    client_id: str = "default",
    history: list[dict] | None = None,
) -> AsyncIterator[dict]:
```

And replace the line inside `stream()`:

```python
        async for event in self.graph.astream_events(
            {"messages": [{"role": "user", "content": user_message}]},
```

with:

```python
        messages = list(history) if history else []
        messages.append({"role": "user", "content": user_message})
        async for event in self.graph.astream_events(
            {"messages": messages},
```

- [ ] **Step 2: Run existing backend tests to ensure nothing broke**

```bash
cd AtlasOS_BE
pytest tests/ -v 2>&1 | tail -10
```

Expected: all existing tests pass.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_BE/lib/runner.py
git commit -m "feat: extend AgentRunner.stream() to accept conversation history"
```

---

### Task 6: Create chat API routes

**Files:**
- Create: `AtlasOS_BE/api/routes/chat.py`
- Create: `AtlasOS_BE/tests/test_chat_routes.py`

- [ ] **Step 1: Write failing tests**

Create `AtlasOS_BE/tests/test_chat_routes.py`:

```python
"""Integration tests for /chat routes — Firestore and auth are mocked."""
import json
import pytest
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient, ASGITransport
from datetime import datetime, timezone

from api.main import app

NOW = datetime.now(timezone.utc)

FAKE_CONV = {
    "id": "conv-1",
    "user_id": "user-123",
    "title": "Hello",
    "created_at": NOW,
    "updated_at": NOW,
}

HEADERS = {"Authorization": "Bearer test-token"}


@pytest.fixture(autouse=True)
def mock_auth():
    with patch("api.dependencies.firebase_auth.verify_id_token", return_value={"uid": "user-123"}):
        yield


@pytest.mark.asyncio
async def test_list_agents():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/chat/agents", headers=HEADERS)
    assert response.status_code == 200
    data = response.json()
    assert any(a["id"] == "seo_brief" for a in data)


@pytest.mark.asyncio
async def test_create_conversation():
    with patch("api.routes.chat.ChatRepo") as MockRepo:
        instance = MockRepo.return_value
        instance.create_conversation = AsyncMock(return_value=FAKE_CONV)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/chat/conversations", headers=HEADERS)

    assert response.status_code == 200
    assert response.json()["id"] == "conv-1"


@pytest.mark.asyncio
async def test_list_conversations():
    with patch("api.routes.chat.ChatRepo") as MockRepo:
        instance = MockRepo.return_value
        instance.list_conversations = AsyncMock(return_value=[FAKE_CONV])

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/chat/conversations", headers=HEADERS)

    assert response.status_code == 200
    assert len(response.json()) == 1


@pytest.mark.asyncio
async def test_get_messages_returns_404_for_missing_conversation():
    with patch("api.routes.chat.ChatRepo") as MockRepo:
        instance = MockRepo.return_value
        instance.get_conversation = AsyncMock(return_value=None)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/chat/conversations/missing/messages", headers=HEADERS)

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_delete_conversation():
    with patch("api.routes.chat.ChatRepo") as MockRepo:
        instance = MockRepo.return_value
        instance.get_conversation = AsyncMock(return_value=FAKE_CONV)
        instance.delete_conversation = AsyncMock()

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.delete("/chat/conversations/conv-1", headers=HEADERS)

    assert response.status_code == 204
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd AtlasOS_BE
pytest tests/test_chat_routes.py -v
```

Expected: FAIL — chat routes do not exist.

- [ ] **Step 3: Create `api/routes/chat.py`**

Create `AtlasOS_BE/api/routes/chat.py`:

```python
"""Chat API routes — conversations, messages, and SSE streaming."""
import json as _json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from agents.registry import AGENTS, get_runner
from api.dependencies import get_current_user
from lib.chat_models import SendMessageRequest, UpdateTitleRequest
from lib.chat_repo import ChatRepo

router = APIRouter(prefix="/chat", tags=["chat"])


# ---------------------------------------------------------------------------
# Agents
# ---------------------------------------------------------------------------


@router.get("/agents")
async def list_agents(_uid: str = Depends(get_current_user)) -> list[dict]:
    return [
        {"id": info.id, "name": info.name, "description": info.description}
        for info in AGENTS.values()
    ]


# ---------------------------------------------------------------------------
# Conversations
# ---------------------------------------------------------------------------


@router.get("/conversations")
async def list_conversations(uid: str = Depends(get_current_user)) -> list[dict]:
    return await ChatRepo().list_conversations(uid)


@router.post("/conversations")
async def create_conversation(uid: str = Depends(get_current_user)) -> dict:
    return await ChatRepo().create_conversation(uid, "New conversation")


@router.patch("/conversations/{conversation_id}")
async def update_conversation(
    conversation_id: str,
    body: UpdateTitleRequest,
    uid: str = Depends(get_current_user),
) -> dict:
    repo = ChatRepo()
    conv = await repo.get_conversation(conversation_id, uid)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    await repo.update_conversation(conversation_id, title=body.title)
    return {"ok": True}


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: str,
    uid: str = Depends(get_current_user),
) -> None:
    repo = ChatRepo()
    conv = await repo.get_conversation(conversation_id, uid)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    await repo.delete_conversation(conversation_id)


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------


@router.get("/conversations/{conversation_id}/messages")
async def list_messages(
    conversation_id: str,
    uid: str = Depends(get_current_user),
) -> list[dict]:
    repo = ChatRepo()
    conv = await repo.get_conversation(conversation_id, uid)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return await repo.list_messages(conversation_id)


@router.post("/conversations/{conversation_id}/messages")
async def send_message(
    conversation_id: str,
    body: SendMessageRequest,
    uid: str = Depends(get_current_user),
) -> StreamingResponse:
    repo = ChatRepo()
    conv = await repo.get_conversation(conversation_id, uid)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    runner = get_runner(body.agent_id)
    if runner is None:
        raise HTTPException(status_code=400, detail=f"Unknown agent: {body.agent_id}")

    # Save user message
    await repo.add_message(conversation_id, "user", body.content, None)

    # Load full history (excluding the message we just added) for context
    all_messages = await repo.list_messages(conversation_id)
    history = [
        {"role": msg["role"], "content": str(msg["content"])}
        for msg in all_messages[:-1]  # exclude the user message we just saved
    ]

    # Auto-set title from first user message
    if len(all_messages) == 1:
        title = body.content[:50]
        await repo.update_conversation(conversation_id, title=title)

    return StreamingResponse(
        _stream_and_save(runner, body.content, history, repo, conversation_id, body.agent_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _stream_and_save(
    runner: Any,
    user_message: str,
    history: list[dict],
    repo: ChatRepo,
    conversation_id: str,
    agent_id: str,
) -> AsyncIterator[str]:
    """Stream agent events to the client and persist the final response."""
    final_content: str | dict | None = None

    try:
        async for event in runner.stream(user_message, history=history):
            yield f"data: {_json.dumps(event)}\n\n"
            if event.get("type") == "result":
                final_content = event.get("data")
            elif event.get("type") == "error":
                final_content = event.get("message", "Agent error")
    except Exception as exc:
        error_event = {"type": "error", "message": str(exc)}
        yield f"data: {_json.dumps(error_event)}\n\n"
        final_content = str(exc)

    # Save the assistant's response to Firestore
    if final_content is not None:
        await repo.add_message(conversation_id, "assistant", final_content, agent_id)

    yield f"data: {_json.dumps({'type': 'done'})}\n\n"
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd AtlasOS_BE
pytest tests/test_chat_routes.py -v
```

Expected: PASS (5 tests).

- [ ] **Step 5: Commit**

```bash
git add AtlasOS_BE/api/routes/chat.py AtlasOS_BE/tests/test_chat_routes.py
git commit -m "feat: add chat API routes (conversations, messages, SSE streaming)"
```

---

### Task 7: Register chat router in `api/main.py`

**Files:**
- Modify: `AtlasOS_BE/api/main.py`

- [ ] **Step 1: Import and register the chat router**

In `AtlasOS_BE/api/main.py`, add this import after the existing `from api.routes import seo_brief` line:

```python
from api.routes import chat
```

And add this line after `app.include_router(seo_brief.router)`:

```python
app.include_router(chat.router)
```

- [ ] **Step 2: Run all backend tests**

```bash
cd AtlasOS_BE
pytest tests/ -v 2>&1 | tail -15
```

Expected: all tests pass.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_BE/api/main.py
git commit -m "feat: register chat router in FastAPI app"
```

---

## Frontend Tasks

### Task 8: Install `ngx-markdown` and create TypeScript models

**Files:**
- Modify: `AtlasOS_FE/atlas-web/package.json` (via npm install)
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/models/conversation.model.ts`
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/models/message.model.ts`
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/models/agent.model.ts`

- [ ] **Step 1: Install `ngx-markdown`**

```bash
cd AtlasOS_FE/atlas-web
npm install ngx-markdown marked
```

Expected: installs without errors.

- [ ] **Step 1b: Register `provideMarkdown()` in `app.config.ts`**

Add this import to `AtlasOS_FE/atlas-web/src/app/app.config.ts`:

```typescript
import { provideMarkdown } from 'ngx-markdown';
```

And add `provideMarkdown()` to the `providers` array in `appConfig`:

```typescript
// add after provideTheming(...)
provideMarkdown(),
```

- [ ] **Step 2: Create `conversation.model.ts`**

Create `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/models/conversation.model.ts`:

```typescript
export type Conversation = {
  id: string;
  title: string;
  createdAt: string;
  updatedAt: string;
};
```

- [ ] **Step 3: Create `message.model.ts`**

Create `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/models/message.model.ts`:

```typescript
export type MessageRole = 'user' | 'assistant';

/** A persisted message loaded from the API. */
export type Message = {
  id: string;
  conversationId: string;
  role: MessageRole;
  /** Plain text / markdown string, or a structured JSON object from an agent. */
  content: string | Record<string, unknown>;
  agentId: string | null;
  createdAt: string;
};

/** An in-progress assistant message shown while the stream is active. */
export type PendingMessage = {
  role: 'assistant';
  agentId: string;
  /** Step labels emitted by the agent while it runs tools. */
  steps: string[];
  /** Set when the agent emits a result or the stream completes. */
  content: string | Record<string, unknown> | null;
  isStreaming: boolean;
  error: string | null;
};

export type ChatSseStep = { type: 'step'; label: string };
export type ChatSseResult = { type: 'result'; data: unknown };
export type ChatSseError = { type: 'error'; message: string };
export type ChatSseDone = { type: 'done' };
export type ChatSseEvent = ChatSseStep | ChatSseResult | ChatSseError | ChatSseDone;
```

- [ ] **Step 4: Create `agent.model.ts`**

Create `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/models/agent.model.ts`:

```typescript
export type Agent = {
  id: string;
  name: string;
  description: string;
};
```

- [ ] **Step 5: Commit**

```bash
git add AtlasOS_FE/atlas-web/package.json AtlasOS_FE/atlas-web/package-lock.json \
  AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/models/
git commit -m "feat: install ngx-markdown and add chat TypeScript models"
```

---

### Task 9: Create `ChatService`

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/chat.service.ts`
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/chat.service.spec.ts`

- [ ] **Step 1: Write failing test**

Create `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/chat.service.spec.ts`:

```typescript
import { TestBed } from '@angular/core/testing';
import { HttpClient } from '@angular/common/http';
import { of } from 'rxjs';
import { ChatService } from './chat.service';

describe('ChatService', () => {
  let service: ChatService;
  let httpSpy: { get: ReturnType<typeof vi.fn>; post: ReturnType<typeof vi.fn>; delete: ReturnType<typeof vi.fn>; patch: ReturnType<typeof vi.fn> };

  beforeEach(() => {
    httpSpy = {
      get: vi.fn(),
      post: vi.fn(),
      delete: vi.fn(),
      patch: vi.fn(),
    };

    TestBed.configureTestingModule({
      providers: [{ provide: HttpClient, useValue: httpSpy }],
    });
    service = TestBed.inject(ChatService);
  });

  it('getAgents() calls GET /chat/agents', (done) => {
    const agents = [{ id: 'seo_brief', name: 'SEO Brief', description: '' }];
    httpSpy.get.mockReturnValue(of(agents));

    service.getAgents().subscribe((result) => {
      expect(result).toEqual(agents);
      expect(httpSpy.get).toHaveBeenCalledWith(expect.stringContaining('/chat/agents'));
      done();
    });
  });

  it('createConversation() calls POST /chat/conversations', (done) => {
    const conv = { id: 'c1', title: 'New conversation', createdAt: '', updatedAt: '' };
    httpSpy.post.mockReturnValue(of(conv));

    service.createConversation().subscribe((result) => {
      expect(result.id).toBe('c1');
      done();
    });
  });

  it('deleteConversation() calls DELETE /chat/conversations/:id', (done) => {
    httpSpy.delete.mockReturnValue(of(null));

    service.deleteConversation('c1').subscribe(() => {
      expect(httpSpy.delete).toHaveBeenCalledWith(expect.stringContaining('/chat/conversations/c1'));
      done();
    });
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd AtlasOS_FE/atlas-web
npx ng test atlas-web --include="**/chat.service.spec.ts" --watch=false
```

Expected: FAIL — `chat.service.ts` does not exist.

- [ ] **Step 3: Create `chat.service.ts`**

Create `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/chat.service.ts`:

```typescript
import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { map, Observable } from 'rxjs';
import { environment } from '@/environments/environment';
import type { Agent } from '../models/agent.model';
import type { Conversation } from '../models/conversation.model';
import type { Message } from '../models/message.model';

/**
 * The FastAPI backend returns Firestore documents with snake_case field names.
 * These mappers convert them to the camelCase TypeScript models used in the UI.
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
function mapConversation(raw: any): Conversation {
  return {
    id: raw.id,
    title: raw.title,
    createdAt: raw.created_at,
    updatedAt: raw.updated_at,
  };
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function mapMessage(raw: any): Message {
  return {
    id: raw.id,
    conversationId: raw.conversation_id,
    role: raw.role,
    content: raw.content,
    agentId: raw.agent_id,
    createdAt: raw.created_at,
  };
}

@Injectable({ providedIn: 'root' })
export class ChatService {
  private http = inject(HttpClient);
  private base = environment.apiBaseUrl.replace(/\/$/, '');

  getAgents(): Observable<Agent[]> {
    return this.http.get<Agent[]>(`${this.base}/chat/agents`);
  }

  getConversations(): Observable<Conversation[]> {
    return this.http
      .get<unknown[]>(`${this.base}/chat/conversations`)
      .pipe(map((list) => list.map(mapConversation)));
  }

  createConversation(): Observable<Conversation> {
    return this.http
      .post<unknown>(`${this.base}/chat/conversations`, {})
      .pipe(map(mapConversation));
  }

  getMessages(conversationId: string): Observable<Message[]> {
    return this.http
      .get<unknown[]>(`${this.base}/chat/conversations/${conversationId}/messages`)
      .pipe(map((list) => list.map(mapMessage)));
  }

  updateTitle(conversationId: string, title: string): Observable<void> {
    return this.http.patch<void>(
      `${this.base}/chat/conversations/${conversationId}`,
      { title },
    );
  }

  deleteConversation(conversationId: string): Observable<void> {
    return this.http.delete<void>(
      `${this.base}/chat/conversations/${conversationId}`,
    );
  }
}
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd AtlasOS_FE/atlas-web
npx ng test atlas-web --include="**/chat.service.spec.ts" --watch=false
```

Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/chat.service.ts \
  AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/chat.service.spec.ts
git commit -m "feat: add ChatService for conversation and message HTTP calls"
```

---

### Task 10: Create `StreamService`

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/stream.service.ts`
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/stream.service.spec.ts`

- [ ] **Step 1: Write failing test**

Create `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/stream.service.spec.ts`:

```typescript
import { TestBed } from '@angular/core/testing';
import { signal } from '@angular/core';
import { StreamService } from './stream.service';
import { AuthService } from '@/app/core/auth';
import type { ChatSseEvent } from '../models/message.model';

function makeReadableStream(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
}

describe('StreamService', () => {
  let service: StreamService;

  beforeEach(() => {
    const mockUser = { getIdToken: async () => 'test-token' };
    TestBed.configureTestingModule({
      providers: [
        { provide: AuthService, useValue: { currentUser: signal(mockUser) } },
      ],
    });
    service = TestBed.inject(StreamService);
  });

  afterEach(() => vi.unstubAllGlobals());

  it('emits step, result, and done events from SSE stream', async () => {
    const chunk =
      'data: {"type":"step","label":"Fetching..."}\n\n' +
      'data: {"type":"result","data":{"title":"Test"}}\n\n' +
      'data: {"type":"done"}\n\n';

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, body: makeReadableStream([chunk]) }),
    );

    const events: ChatSseEvent[] = await new Promise((resolve, reject) => {
      const collected: ChatSseEvent[] = [];
      service
        .sendMessage('conv-1', 'hello', 'seo_brief')
        .subscribe({ next: (e) => collected.push(e), complete: () => resolve(collected), error: reject });
    });

    expect(events[0]).toEqual({ type: 'step', label: 'Fetching...' });
    expect(events[1]).toEqual({ type: 'result', data: { title: 'Test' } });
    expect(events[2]).toEqual({ type: 'done' });
  });

  it('errors the observable when fetch returns non-ok response', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: false, status: 500, body: null }),
    );

    const errorMsg: string = await new Promise((resolve) => {
      service
        .sendMessage('conv-1', 'hello', 'seo_brief')
        .subscribe({ error: (e: Error) => resolve(e.message) });
    });

    expect(errorMsg).toContain('500');
  });

  it('calls abort() when subscriber unsubscribes', async () => {
    const abortSpy = vi.spyOn(AbortController.prototype, 'abort');
    vi.stubGlobal('fetch', vi.fn().mockReturnValue(new Promise(() => {})));

    const sub = service
      .sendMessage('conv-1', 'hello', 'seo_brief')
      .subscribe({ next: () => {}, error: () => {} });
    sub.unsubscribe();

    expect(abortSpy).toHaveBeenCalledTimes(1);
    abortSpy.mockRestore();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd AtlasOS_FE/atlas-web
npx ng test atlas-web --include="**/stream.service.spec.ts" --watch=false
```

Expected: FAIL — `stream.service.ts` does not exist.

- [ ] **Step 3: Create `stream.service.ts`**

Create `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/stream.service.ts`:

```typescript
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '@/environments/environment';
import { AuthService } from '@/app/core/auth';
import type { ChatSseEvent } from '../models/message.model';

@Injectable({ providedIn: 'root' })
export class StreamService {
  private auth = inject(AuthService);
  private base = environment.apiBaseUrl.replace(/\/$/, '');

  sendMessage(
    conversationId: string,
    content: string,
    agentId: string,
  ): Observable<ChatSseEvent> {
    return new Observable<ChatSseEvent>((observer) => {
      const controller = new AbortController();

      const user = this.auth.currentUser();
      const tokenPromise = user ? user.getIdToken() : Promise.resolve(null);

      tokenPromise
        .then((token) =>
          fetch(`${this.base}/chat/conversations/${conversationId}/messages`, {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              ...(token ? { Authorization: `Bearer ${token}` } : {}),
            },
            body: JSON.stringify({ content, agent_id: agentId }),
            signal: controller.signal,
          }),
        )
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
              const data = part.replace(/^data:\s*/, '').trim();
              if (!data) continue;
              try {
                observer.next(JSON.parse(data) as ChatSseEvent);
              } catch {
                // malformed SSE line — skip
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
}
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd AtlasOS_FE/atlas-web
npx ng test atlas-web --include="**/stream.service.spec.ts" --watch=false
```

Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/stream.service.ts \
  AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/stream.service.spec.ts
git commit -m "feat: add StreamService for SSE chat streaming"
```

---

### Task 11: Create `SpeechService`

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/speech.service.ts`

- [ ] **Step 1: Create `speech.service.ts`**

Create `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/speech.service.ts`:

```typescript
import { Injectable, signal } from '@angular/core';
import { Observable } from 'rxjs';

@Injectable({ providedIn: 'root' })
export class SpeechService {
  readonly isSupported =
    typeof window !== 'undefined' &&
    ('SpeechRecognition' in window || 'webkitSpeechRecognition' in window);

  readonly isListening = signal(false);

  private recognition: SpeechRecognition | null = null;

  /**
   * Start listening. Emits the transcribed text and completes.
   * Errors if speech recognition is unsupported or the user denies the mic.
   */
  listen(): Observable<string> {
    return new Observable<string>((observer) => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const Ctor = (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition;
      if (!Ctor) {
        observer.error(new Error('Speech recognition is not supported in this browser'));
        return;
      }

      this.recognition = new Ctor() as SpeechRecognition;
      this.recognition.lang = 'en-US';
      this.recognition.interimResults = false;
      this.recognition.maxAlternatives = 1;

      this.recognition.onresult = (event: SpeechRecognitionEvent) => {
        const transcript = event.results[0][0].transcript;
        observer.next(transcript);
        observer.complete();
        this.isListening.set(false);
      };

      this.recognition.onerror = () => {
        observer.error(new Error('Speech recognition error'));
        this.isListening.set(false);
      };

      this.recognition.onend = () => {
        this.isListening.set(false);
      };

      this.recognition.start();
      this.isListening.set(true);

      return () => {
        this.recognition?.stop();
        this.isListening.set(false);
      };
    });
  }

  stop(): void {
    this.recognition?.stop();
  }
}
```

- [ ] **Step 2: Verify compilation**

```bash
cd AtlasOS_FE/atlas-web
npx ng build atlas-web --configuration=development 2>&1 | grep -E "Error|error" | head -5 || echo "No errors"
```

Expected: no errors.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/services/speech.service.ts
git commit -m "feat: add SpeechService wrapping Web Speech API"
```

---

### Task 12: Create `ConversationSidebar` component

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/conversation-sidebar/conversation-sidebar.ts`

- [ ] **Step 1: Create component**

Create `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/conversation-sidebar/conversation-sidebar.ts`:

```typescript
import {
  Component,
  computed,
  inject,
  input,
  output,
} from '@angular/core';
import { RouterLink, RouterLinkActive } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatTooltipModule } from '@angular/material/tooltip';
import { DatePipe } from '@angular/common';
import type { Conversation } from '../../models/conversation.model';

type ConversationGroup = { label: string; items: Conversation[] };

@Component({
  selector: 'conversation-sidebar',
  imports: [RouterLink, RouterLinkActive, MatButtonModule, MatIconModule, MatTooltipModule, DatePipe],
  template: `
    <div class="flex h-full flex-col gap-2 p-3">
      <!-- New Chat button -->
      <button
        mat-stroked-button
        class="w-full justify-start gap-2"
        (click)="newChat.emit()"
      >
        <mat-icon svgIcon="plus" />
        New chat
      </button>

      <!-- Conversation groups -->
      <div class="flex-auto overflow-y-auto">
        @for (group of groups(); track group.label) {
          <div class="mt-4">
            <div class="px-2 text-xs font-semibold uppercase tracking-wide text-neutral-400">
              {{ group.label }}
            </div>
            @for (conv of group.items; track conv.id) {
              <a
                class="mt-1 flex cursor-pointer items-center justify-between rounded-lg px-3 py-2 text-sm hover:bg-neutral-100 dark:hover:bg-neutral-800"
                [class.bg-neutral-100]="activeId() === conv.id"
                [class.dark:bg-neutral-800]="activeId() === conv.id"
                [routerLink]="['/admin/chats', conv.id]"
              >
                <span class="truncate">{{ conv.title }}</span>
                <button
                  mat-icon-button
                  class="h-6 w-6 flex-shrink-0 opacity-0 group-hover:opacity-100"
                  [matTooltip]="'Delete'"
                  (click)="$event.preventDefault(); deleteConv.emit(conv.id)"
                >
                  <mat-icon class="text-base" svgIcon="trash-2" />
                </button>
              </a>
            }
          </div>
        }
      </div>
    </div>
  `,
})
export class ConversationSidebar {
  readonly conversations = input<Conversation[]>([]);
  readonly activeId = input<string | null>(null);

  readonly newChat = output<void>();
  readonly deleteConv = output<string>();

  readonly groups = computed<ConversationGroup[]>(() => {
    const now = new Date();
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const yesterday = new Date(today);
    yesterday.setDate(today.getDate() - 1);
    const last7 = new Date(today);
    last7.setDate(today.getDate() - 7);

    const buckets: Record<string, Conversation[]> = {
      Today: [],
      Yesterday: [],
      'Last 7 days': [],
      Older: [],
    };

    for (const conv of this.conversations()) {
      const d = new Date(conv.updatedAt);
      if (d >= today) buckets['Today'].push(conv);
      else if (d >= yesterday) buckets['Yesterday'].push(conv);
      else if (d >= last7) buckets['Last 7 days'].push(conv);
      else buckets['Older'].push(conv);
    }

    return Object.entries(buckets)
      .filter(([, items]) => items.length > 0)
      .map(([label, items]) => ({ label, items }));
  });
}
```

- [ ] **Step 2: Verify compilation**

```bash
cd AtlasOS_FE/atlas-web
npx ng build atlas-web --configuration=development 2>&1 | grep -E "^Error" | head -5 || echo "OK"
```

Expected: OK.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/conversation-sidebar/
git commit -m "feat: add ConversationSidebar component with date grouping"
```

---

### Task 13: Create `MessageBubble` component

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/message-bubble/message-bubble.ts`

- [ ] **Step 1: Create component**

Create `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/message-bubble/message-bubble.ts`:

```typescript
import { Component, computed, input } from '@angular/core';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MarkdownComponent } from 'ngx-markdown';
import type { Message, PendingMessage } from '../../models/message.model';

@Component({
  selector: 'message-bubble',
  imports: [MatProgressSpinnerModule, MarkdownComponent],
  template: `
    <div
      class="flex gap-3 px-4 py-3"
      [class.flex-row-reverse]="isUser()"
    >
      <!-- Avatar -->
      <div
        class="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full text-xs font-semibold"
        [class.bg-indigo-600]="!isUser()"
        [class.text-white]="!isUser()"
        [class.bg-neutral-200]="isUser()"
        [class.dark:bg-neutral-700]="isUser()"
      >
        {{ isUser() ? 'U' : agentInitial() }}
      </div>

      <!-- Content bubble -->
      <div class="max-w-[80%]">
        @if (isUser()) {
          <!-- User message: plain text -->
          <div class="rounded-2xl rounded-tr-sm bg-indigo-600 px-4 py-2.5 text-sm text-white">
            {{ textContent() }}
          </div>
        } @else if (isPending()) {
          <!-- Streaming / pending assistant message -->
          <div class="rounded-2xl rounded-tl-sm bg-neutral-100 px-4 py-2.5 text-sm dark:bg-neutral-800">
            @if (pendingSteps().length > 0) {
              <div class="mb-2 flex flex-col gap-1">
                @for (step of pendingSteps(); track step) {
                  <div class="flex items-center gap-2 text-xs text-neutral-500">
                    <mat-progress-spinner diameter="12" mode="indeterminate" />
                    {{ step }}
                  </div>
                }
              </div>
            } @else {
              <div class="flex items-center gap-2 text-neutral-400">
                <mat-progress-spinner diameter="14" mode="indeterminate" />
                <span class="text-xs">Thinking…</span>
              </div>
            }
            @if (pendingError()) {
              <div class="mt-2 text-xs text-red-600">{{ pendingError() }}</div>
            }
          </div>
        } @else if (isJsonContent()) {
          <!-- Structured JSON response -->
          <div class="rounded-2xl rounded-tl-sm bg-neutral-100 px-4 py-3 dark:bg-neutral-800">
            <div class="mb-1 text-xs font-semibold text-neutral-400">{{ agentBadge() }}</div>
            <pre class="overflow-x-auto text-xs">{{ jsonFormatted() }}</pre>
          </div>
        } @else {
          <!-- Markdown text response -->
          <div class="rounded-2xl rounded-tl-sm bg-neutral-100 px-4 py-2.5 dark:bg-neutral-800">
            <div class="mb-1 text-xs font-semibold text-neutral-400">{{ agentBadge() }}</div>
            <markdown class="prose prose-sm dark:prose-invert max-w-none text-sm" [data]="textContent()" />
          </div>
        }
      </div>
    </div>
  `,
})
export class MessageBubble {
  readonly message = input.required<Message | PendingMessage>();

  readonly isUser = computed(() => this.message().role === 'user');
  readonly isPending = computed(() => 'isStreaming' in this.message() && (this.message() as PendingMessage).isStreaming);
  readonly isJsonContent = computed(() => {
    const content = this.message().content;
    return content !== null && typeof content === 'object';
  });

  readonly textContent = computed(() => {
    const content = this.message().content;
    return typeof content === 'string' ? content : '';
  });

  readonly jsonFormatted = computed(() => {
    const content = this.message().content;
    return typeof content === 'object' && content !== null
      ? JSON.stringify(content, null, 2)
      : '';
  });

  readonly agentBadge = computed(() => {
    const msg = this.message();
    return 'agentId' in msg && msg.agentId ? msg.agentId.replace('_', ' ').toUpperCase() : 'AGENT';
  });

  readonly agentInitial = computed(() => this.agentBadge().charAt(0));

  readonly pendingSteps = computed(() => {
    const msg = this.message() as PendingMessage;
    return msg.steps ?? [];
  });

  readonly pendingError = computed(() => {
    const msg = this.message() as PendingMessage;
    return msg.error ?? null;
  });
}
```

- [ ] **Step 2: Verify compilation**

```bash
cd AtlasOS_FE/atlas-web
npx ng build atlas-web --configuration=development 2>&1 | grep -E "^Error" | head -5 || echo "OK"
```

Expected: OK.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/message-bubble/
git commit -m "feat: add MessageBubble component with markdown, JSON, and streaming states"
```

---

### Task 14: Create `AgentSelector` component

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/agent-selector/agent-selector.ts`

- [ ] **Step 1: Create component**

Create `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/agent-selector/agent-selector.ts`:

```typescript
import { Component, input, model } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule } from '@angular/material/menu';
import type { Agent } from '../../models/agent.model';

@Component({
  selector: 'agent-selector',
  imports: [MatButtonModule, MatIconModule, MatMenuModule],
  template: `
    <button mat-button [matMenuTriggerFor]="menu" class="gap-1 rounded-full border px-3 py-1 text-sm">
      {{ activeAgent()?.name ?? 'Select agent' }}
      <mat-icon class="text-base" svgIcon="chevron-down" />
    </button>

    <mat-menu #menu="matMenu">
      @for (agent of agents(); track agent.id) {
        <button mat-menu-item (click)="selectedAgentId.set(agent.id)">
          <span>{{ agent.name }}</span>
          @if (selectedAgentId() === agent.id) {
            <mat-icon class="ml-auto text-base text-indigo-600" svgIcon="check" />
          }
        </button>
      }
    </mat-menu>
  `,
})
export class AgentSelector {
  readonly agents = input<Agent[]>([]);
  readonly selectedAgentId = model<string>('');

  readonly activeAgent = () =>
    this.agents().find((a) => a.id === this.selectedAgentId());
}
```

- [ ] **Step 2: Verify compilation**

```bash
cd AtlasOS_FE/atlas-web
npx ng build atlas-web --configuration=development 2>&1 | grep -E "^Error" | head -5 || echo "OK"
```

Expected: OK.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/agent-selector/
git commit -m "feat: add AgentSelector dropdown component"
```

---

### Task 15: Create `ChatInput` component

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/chat-input/chat-input.ts`

- [ ] **Step 1: Create component**

Create `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/chat-input/chat-input.ts`:

```typescript
import {
  Component,
  computed,
  ElementRef,
  inject,
  input,
  model,
  output,
  signal,
  viewChild,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatTooltipModule } from '@angular/material/tooltip';
import { SpeechService } from '../../services/speech.service';
import { AgentSelector } from '../agent-selector/agent-selector';
import type { Agent } from '../../models/agent.model';

@Component({
  selector: 'chat-input',
  imports: [FormsModule, MatButtonModule, MatIconModule, MatTooltipModule, AgentSelector],
  template: `
    <div class="rounded-2xl border border-neutral-200 bg-white shadow-sm dark:border-neutral-700 dark:bg-neutral-900">
      <!-- Textarea -->
      <textarea
        #textareaRef
        class="w-full resize-none rounded-t-2xl bg-transparent px-4 pt-3 pb-1 text-sm outline-none"
        rows="1"
        [placeholder]="isStreaming() ? 'Waiting for response…' : 'Message ' + (activeAgentName())"
        [(ngModel)]="text"
        [disabled]="isStreaming()"
        (keydown.enter)="onEnter($event)"
        (input)="autoResize()"
      ></textarea>

      <!-- Bottom bar -->
      <div class="flex items-center gap-2 px-3 pb-2">
        <!-- Agent selector -->
        <agent-selector
          [agents]="agents()"
          [(selectedAgentId)]="selectedAgentId"
        />

        <div class="flex-auto"></div>

        <!-- Mic button -->
        @if (speech.isSupported) {
          <button
            mat-icon-button
            [matTooltip]="speech.isListening() ? 'Stop listening' : 'Voice input'"
            [class.text-red-500]="speech.isListening()"
            (click)="toggleSpeech()"
          >
            <mat-icon svgIcon="mic" />
          </button>
        }

        <!-- Send / Stop button -->
        @if (isStreaming()) {
          <button mat-flat-button class="h-8 rounded-xl" (click)="stop.emit()">
            <mat-icon svgIcon="square" />
            Stop
          </button>
        } @else {
          <button
            mat-flat-button
            class="h-8 rounded-xl"
            [disabled]="!text().trim()"
            (click)="send()"
          >
            <mat-icon svgIcon="send" />
          </button>
        }
      </div>
    </div>
  `,
})
export class ChatInput {
  readonly speech = inject(SpeechService);

  readonly agents = input<Agent[]>([]);
  readonly isStreaming = input(false);

  readonly selectedAgentId = model<string>('');
  readonly text = model('');

  readonly sendMessage = output<{ content: string; agentId: string }>();
  readonly stop = output<void>();

  private textarea = viewChild<ElementRef<HTMLTextAreaElement>>('textareaRef');

  readonly activeAgentName = computed(() => {
    const agent = this.agents().find((a) => a.id === this.selectedAgentId());
    return agent?.name ?? 'agent';
  });

  onEnter(event: KeyboardEvent): void {
    if (!event.shiftKey) {
      event.preventDefault();
      this.send();
    }
  }

  send(): void {
    const content = this.text().trim();
    if (!content || this.isStreaming()) return;
    this.sendMessage.emit({ content, agentId: this.selectedAgentId() });
    this.text.set('');
    this.resetHeight();
  }

  autoResize(): void {
    const el = this.textarea()?.nativeElement;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  }

  private resetHeight(): void {
    const el = this.textarea()?.nativeElement;
    if (el) el.style.height = 'auto';
  }

  toggleSpeech(): void {
    if (this.speech.isListening()) {
      this.speech.stop();
      return;
    }
    this.speech.listen().subscribe({
      next: (transcript) => {
        this.text.update((t) => (t ? `${t} ${transcript}` : transcript));
        this.autoResize();
      },
      error: () => {
        // speech error — silently ignore, user can try again
      },
    });
  }
}
```

- [ ] **Step 2: Verify compilation**

```bash
cd AtlasOS_FE/atlas-web
npx ng build atlas-web --configuration=development 2>&1 | grep -E "^Error" | head -5 || echo "OK"
```

Expected: OK.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/chat-input/
git commit -m "feat: add ChatInput component with agent selector, mic, and send/stop"
```

---

### Task 16: Create `MessageThread` component

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/message-thread/message-thread.ts`

- [ ] **Step 1: Create component**

Create `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/message-thread/message-thread.ts`:

```typescript
import {
  afterNextRender,
  Component,
  effect,
  ElementRef,
  input,
  viewChild,
} from '@angular/core';
import { MessageBubble } from '../message-bubble/message-bubble';
import type { Message, PendingMessage } from '../../models/message.model';

@Component({
  selector: 'message-thread',
  imports: [MessageBubble],
  template: `
    <div #scrollRef class="flex flex-auto flex-col overflow-y-auto py-4">
      @if (messages().length === 0) {
        <div class="flex flex-auto flex-col items-center justify-center gap-3 text-neutral-400">
          <div class="text-4xl">✦</div>
          <div class="text-sm">Send a message to get started</div>
        </div>
      } @else {
        @for (msg of messages(); track $index) {
          <message-bubble [message]="msg" />
        }
      }
    </div>
  `,
})
export class MessageThread {
  readonly messages = input<(Message | PendingMessage)[]>([]);

  private scrollRef = viewChild<ElementRef<HTMLDivElement>>('scrollRef');

  constructor() {
    // Scroll to bottom whenever messages change
    effect(() => {
      this.messages(); // track dependency
      afterNextRender(() => {
        const el = this.scrollRef()?.nativeElement;
        if (el) el.scrollTop = el.scrollHeight;
      });
    });
  }
}
```

- [ ] **Step 2: Verify compilation**

```bash
cd AtlasOS_FE/atlas-web
npx ng build atlas-web --configuration=development 2>&1 | grep -E "^Error" | head -5 || echo "OK"
```

Expected: OK.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/message-thread/
git commit -m "feat: add MessageThread component with auto-scroll"
```

---

### Task 17: Create `ChatLayout` component

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/chat-layout/chat-layout.ts`

- [ ] **Step 1: Create component**

Create `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/chat-layout/chat-layout.ts`:

```typescript
import {
  Component,
  computed,
  effect,
  inject,
  input,
  signal,
  Subscription,
} from '@angular/core';
import { Router } from '@angular/router';
import { ChatService } from '../../services/chat.service';
import { StreamService } from '../../services/stream.service';
import { ConversationSidebar } from '../conversation-sidebar/conversation-sidebar';
import { MessageThread } from '../message-thread/message-thread';
import { ChatInput } from '../chat-input/chat-input';
import type { Agent } from '../../models/agent.model';
import type { Conversation } from '../../models/conversation.model';
import type { Message, PendingMessage } from '../../models/message.model';

@Component({
  selector: 'chat-layout',
  imports: [ConversationSidebar, MessageThread, ChatInput],
  template: `
    <div class="flex h-full overflow-hidden">
      <!-- Conversation sidebar -->
      <div class="w-64 flex-shrink-0 border-r border-neutral-200 dark:border-neutral-700">
        <conversation-sidebar
          [conversations]="conversations()"
          [activeId]="conversationId()"
          (newChat)="startNewChat()"
          (deleteConv)="deleteConversation($event)"
        />
      </div>

      <!-- Main chat area -->
      <div class="flex flex-auto flex-col overflow-hidden">
        <!-- Conversation title -->
        <div class="border-b border-neutral-200 px-6 py-3 text-sm font-semibold dark:border-neutral-700">
          {{ activeTitle() }}
        </div>

        <!-- Message thread -->
        <message-thread [messages]="messages()" />

        <!-- Input bar -->
        <div class="border-t border-neutral-200 p-4 dark:border-neutral-700">
          <chat-input
            [agents]="agents()"
            [isStreaming]="isStreaming()"
            [(selectedAgentId)]="selectedAgentId"
            (sendMessage)="send($event)"
            (stop)="stopStreaming()"
          />
        </div>
      </div>
    </div>
  `,
})
export class ChatLayout {
  private chatService = inject(ChatService);
  private streamService = inject(StreamService);
  private router = inject(Router);

  /** Pass the :id param from the route. Null = new chat. */
  readonly conversationId = input<string | null>(null);

  readonly conversations = signal<Conversation[]>([]);
  readonly messages = signal<(Message | PendingMessage)[]>([]);
  readonly agents = signal<Agent[]>([]);
  readonly isStreaming = signal(false);
  readonly selectedAgentId = signal('');

  private streamSub: Subscription | null = null;

  readonly activeTitle = computed(() => {
    const id = this.conversationId();
    if (!id) return 'New chat';
    return this.conversations().find((c) => c.id === id)?.title ?? 'Chat';
  });

  constructor() {
    // Load agents
    this.chatService.getAgents().subscribe((agents) => {
      this.agents.set(agents);
      if (agents.length > 0 && !this.selectedAgentId()) {
        this.selectedAgentId.set(agents[0].id);
      }
    });

    // Load conversation list
    this.chatService.getConversations().subscribe((convs) => {
      this.conversations.set(convs);
    });

    // Load messages when conversationId changes
    effect(() => {
      const id = this.conversationId();
      this.messages.set([]);
      if (id) {
        this.chatService.getMessages(id).subscribe((msgs) => {
          this.messages.set(msgs);
        });
      }
    });
  }

  startNewChat(): void {
    this.router.navigate(['/admin/chats/new']);
  }

  deleteConversation(id: string): void {
    this.chatService.deleteConversation(id).subscribe(() => {
      this.conversations.update((list) => list.filter((c) => c.id !== id));
      if (this.conversationId() === id) {
        this.router.navigate(['/admin/chats/new']);
      }
    });
  }

  send(event: { content: string; agentId: string }): void {
    if (this.isStreaming()) return;

    const conversationId = this.conversationId();
    if (!conversationId) {
      // Create conversation, navigate, then send
      this.chatService.createConversation().subscribe((conv) => {
        this.conversations.update((list) => [conv, ...list]);
        this.router.navigate(['/admin/chats', conv.id], { replaceUrl: true }).then(() => {
          // After navigation, conversationId input will update via the route
          // But we need to send immediately — use the conv.id directly
          this._doSend(conv.id, event.content, event.agentId);
        });
      });
    } else {
      this._doSend(conversationId, event.content, event.agentId);
    }
  }

  private _doSend(conversationId: string, content: string, agentId: string): void {
    // Add user message optimistically
    this.messages.update((msgs) => [
      ...msgs,
      {
        id: crypto.randomUUID(),
        conversationId,
        role: 'user' as const,
        content,
        agentId: null,
        createdAt: new Date().toISOString(),
      },
    ]);

    // Add pending assistant message
    const pending: PendingMessage = {
      role: 'assistant',
      agentId,
      steps: [],
      content: null,
      isStreaming: true,
      error: null,
    };
    this.messages.update((msgs) => [...msgs, pending]);
    this.isStreaming.set(true);

    this.streamSub = this.streamService
      .sendMessage(conversationId, content, agentId)
      .subscribe({
        next: (event) => {
          this.messages.update((msgs) => {
            const last = msgs[msgs.length - 1] as PendingMessage;
            if (event.type === 'step') {
              return [...msgs.slice(0, -1), { ...last, steps: [...last.steps, event.label] }];
            }
            if (event.type === 'result') {
              return [...msgs.slice(0, -1), { ...last, content: event.data as Record<string, unknown> }];
            }
            if (event.type === 'error') {
              return [...msgs.slice(0, -1), { ...last, error: event.message, isStreaming: false }];
            }
            if (event.type === 'done') {
              return [...msgs.slice(0, -1), { ...last, isStreaming: false }];
            }
            return msgs;
          });

          if (event.type === 'done' || event.type === 'error') {
            this.isStreaming.set(false);
          }
        },
        error: (err: Error) => {
          this.messages.update((msgs) => {
            const last = msgs[msgs.length - 1] as PendingMessage;
            return [...msgs.slice(0, -1), { ...last, error: err.message, isStreaming: false }];
          });
          this.isStreaming.set(false);
        },
      });
  }

  stopStreaming(): void {
    this.streamSub?.unsubscribe();
    this.streamSub = null;
    this.messages.update((msgs) => {
      const last = msgs[msgs.length - 1];
      if (last && 'isStreaming' in last && (last as PendingMessage).isStreaming) {
        return [...msgs.slice(0, -1), { ...(last as PendingMessage), isStreaming: false }];
      }
      return msgs;
    });
    this.isStreaming.set(false);
  }
}
```

- [ ] **Step 2: Verify compilation**

```bash
cd AtlasOS_FE/atlas-web
npx ng build atlas-web --configuration=development 2>&1 | grep -E "^Error" | head -5 || echo "OK"
```

Expected: OK.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/components/chat-layout/
git commit -m "feat: add ChatLayout orchestrator component"
```

---

### Task 18: Wire `new-chat.ts`, `chat-history.ts`, and update routes

**Files:**
- Modify: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/features/new-chat.ts`
- Modify: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/features/chat-history.ts`
- Modify: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/routes.ts`

- [ ] **Step 1: Replace `new-chat.ts`**

Replace the full contents of `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/features/new-chat.ts`:

```typescript
import { Component } from '@angular/core';
import { ChatLayout } from '../components/chat-layout/chat-layout';

@Component({
  selector: 'new-chat',
  imports: [ChatLayout],
  template: `<chat-layout [conversationId]="null" />`,
  styles: [`:host { display: flex; flex: 1; overflow: hidden; }`],
})
export default class NewChat {}
```

- [ ] **Step 2: Replace `chat-history.ts`**

Replace the full contents of `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/features/chat-history.ts`:

```typescript
import { Component, input } from '@angular/core';
import { ChatLayout } from '../components/chat-layout/chat-layout';

@Component({
  selector: 'chat-history',
  imports: [ChatLayout],
  template: `<chat-layout [conversationId]="id()" />`,
  styles: [`:host { display: flex; flex: 1; overflow: hidden; }`],
})
export default class ChatHistory {
  /** Bound from the route param :id via Angular's withComponentInputBinding(). */
  readonly id = input<string | null>(null);
}
```

- [ ] **Step 3: Update `routes.ts` to add the `:id` conversation route**

Replace the full contents of `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/routes.ts`:

```typescript
import { Routes } from '@angular/router';

const routes: Routes = [
  {
    path: '',
    pathMatch: 'full',
    redirectTo: 'new',
  },
  {
    path: 'new',
    loadComponent: () => import('./features/new-chat'),
  },
  {
    path: 'history',
    loadComponent: () => import('./features/chat-history'),
  },
  {
    path: ':id',
    loadComponent: () => import('./features/chat-history'),
  },
];

export default routes;
```

- [ ] **Step 4: Update the routes spec to cover the new :id route**

Replace the contents of `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/routes.spec.ts`:

```typescript
import routes from './routes';

describe('Chats routes', () => {
  it('defines new, history, and :id routes', () => {
    const paths = routes.map((route) => route.path);

    expect(paths).toContain('new');
    expect(paths).toContain('history');
    expect(paths).toContain(':id');
  });
});
```

- [ ] **Step 5: Run the routes spec**

```bash
cd AtlasOS_FE/atlas-web
npx ng test atlas-web --include="**/chats/routes.spec.ts" --watch=false
```

Expected: PASS (1 test).

- [ ] **Step 6: Build to verify the complete app compiles**

```bash
cd AtlasOS_FE/atlas-web
npx ng build atlas-web --configuration=development 2>&1 | tail -5
```

Expected: `Build at:` with no errors.

- [ ] **Step 7: Commit**

```bash
git add \
  AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/features/ \
  AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/routes.ts \
  AtlasOS_FE/atlas-web/src/app/domains/admin/modules/chats/routes.spec.ts
git commit -m "feat: wire ChatLayout into new-chat and chat-history pages, add :id route"
```

---

### Task 19: Run all tests

- [ ] **Step 1: Run all backend tests**

```bash
cd AtlasOS_BE
pytest tests/ -v
```

Expected: all tests pass.

- [ ] **Step 2: Run all frontend tests**

```bash
cd AtlasOS_FE/atlas-web
npx ng test atlas-web --watch=false
```

Expected: all tests pass.

- [ ] **Step 3: Final build check**

```bash
cd AtlasOS_FE/atlas-web
npx ng build atlas-web --configuration=development 2>&1 | tail -5
```

Expected: `Build at:` with no errors.

- [ ] **Step 4: Commit if everything passes**

```bash
git add -A
git commit -m "chore: all chat interface tests passing"
```

---

**Plan 2 complete.** The app now has:
- Persistent multi-agent conversations stored in Firestore
- SSE streaming from FastAPI → Angular with step indicators and result rendering
- Markdown + JSON message bubbles
- Voice input via Web Speech API
- Stop generation support
- Conversation history sidebar with date grouping and delete
