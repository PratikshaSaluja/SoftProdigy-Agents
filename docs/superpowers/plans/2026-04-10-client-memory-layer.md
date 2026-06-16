# Client Memory Layer — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the client data foundation — Firestore client profiles, shared memory subcollection, Pinecone semantic search — and expose it via FastAPI CRUD endpoints and an Angular Clients module.

**Architecture:** Each client is a Firestore document under `clients/{client_id}` with a `memories` subcollection. When a memory is written, its content is embedded synchronously via OpenAI `text-embedding-3-small` and upserted to Pinecone. Memory reads use Pinecone for semantic search (filtered by `client_id`), then batch-fetch full documents from Firestore by ID. All routes are protected by the existing `get_current_user` dependency.

**Tech Stack:** Python `pinecone>=5.0`, `openai>=1.0`, FastAPI, Pydantic v2, `google-cloud-firestore`, Angular 21 signals, Angular Material, Tailwind CSS.

**Prerequisite:** `api/dependencies.py` with `get_current_user` exists (complete from auth plan).

---

## File Map

### Backend — New
| File | Responsibility |
|---|---|
| `AtlasOS_BE/lib/client_models.py` | Pydantic models: `ClientCreate`, `ClientUpdate`, `ClientProfile`, `MemoryWrite`, `Memory` |
| `AtlasOS_BE/lib/pinecone_client.py` | Pinecone singleton — returns index handle |
| `AtlasOS_BE/lib/embeddings.py` | OpenAI `text-embedding-3-small` async wrapper |
| `AtlasOS_BE/lib/client_repo.py` | Firestore CRUD for `clients` collection |
| `AtlasOS_BE/lib/memory_service.py` | Write memory (Firestore + Pinecone); list; semantic search |
| `AtlasOS_BE/api/routes/clients.py` | `GET/POST /clients`, `GET/PATCH /clients/:id` |
| `AtlasOS_BE/api/routes/memories.py` | `POST /memories`, `GET /memories/client/:id`, `POST /memories/search` |
| `AtlasOS_BE/tests/test_client_repo.py` | Unit tests for `ClientRepo` |
| `AtlasOS_BE/tests/test_memory_service.py` | Unit tests for `MemoryService` |
| `AtlasOS_BE/tests/test_client_routes.py` | Route integration tests for `/clients` |
| `AtlasOS_BE/tests/test_memory_routes.py` | Route integration tests for `/memories` |

### Backend — Modified
| File | Change |
|---|---|
| `AtlasOS_BE/requirements.txt` | Add `pinecone>=5.0`, `openai>=1.0` |
| `AtlasOS_BE/tests/conftest.py` | Add `PINECONE_API_KEY`, `OPENAI_API_KEY` env vars; patch `get_index` and `embed_text` |
| `AtlasOS_BE/api/main.py` | Register `clients` and `memories` routers |

### Frontend — New
| File | Responsibility |
|---|---|
| `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/models/client.model.ts` | `Client`, `ClientIntegrations` TypeScript interfaces |
| `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/models/memory.model.ts` | `Memory`, `MemoryWrite` TypeScript interfaces |
| `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/services/client.service.ts` | HTTP client for all client + memory endpoints |
| `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/components/client-card/client-card.ts` | Display card for a single client |
| `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/components/client-form/client-form.ts` | Create/edit client reactive form |
| `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/components/memory-timeline/memory-timeline.ts` | Chronological memory list for a client |
| `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/features/client-list.ts` | Route component: lists all clients with create button |
| `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/features/client-detail.ts` | Route component: client profile + memory timeline |
| `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/routes.ts` | Angular lazy routes for clients module |

### Frontend — Modified
| File | Change |
|---|---|
| `AtlasOS_FE/atlas-web/src/app/domains/admin/routes.ts` | Add `/clients` lazy route |

---

## Task 1: Install dependencies

**Files:**
- Modify: `AtlasOS_BE/requirements.txt`

- [ ] **Step 1: Add packages to requirements.txt**

Add these two lines to `AtlasOS_BE/requirements.txt`:

```
pinecone>=5.0
openai>=1.0
```

- [ ] **Step 2: Install**

```bash
cd AtlasOS_BE
pip install "pinecone>=5.0" "openai>=1.0"
```

Expected: installs without errors. `pinecone` and `openai` appear in `pip list`.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_BE/requirements.txt
git commit -m "chore: add pinecone and openai dependencies"
```

---

## Task 2: Update conftest.py with new mocks

**Files:**
- Modify: `AtlasOS_BE/tests/conftest.py`

- [ ] **Step 1: Add env vars and patches to conftest.py**

Add the following to the bottom of `AtlasOS_BE/tests/conftest.py`:

```python
os.environ.setdefault("PINECONE_API_KEY", "test-pinecone-key")
os.environ.setdefault("PINECONE_INDEX_NAME", "atlas-os-memories-test")
os.environ.setdefault("OPENAI_API_KEY", "test-openai-key")

# Prevent Pinecone from making real network calls during tests.
_mock_pinecone_index = MagicMock()
patch("lib.pinecone_client.get_index", return_value=_mock_pinecone_index).start()

# Prevent OpenAI from making real network calls during tests.
_mock_embed = MagicMock(return_value=[0.1] * 1536)
patch("lib.embeddings.embed_text", new=_mock_embed).start()
```

- [ ] **Step 2: Verify existing tests still pass**

```bash
cd AtlasOS_BE
pytest tests/ -v --tb=short
```

Expected: all existing tests pass (no new failures from the conftest changes).

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_BE/tests/conftest.py
git commit -m "test: add Pinecone and OpenAI mocks to conftest"
```

---

## Task 3: Pydantic models

**Files:**
- Create: `AtlasOS_BE/lib/client_models.py`

- [ ] **Step 1: Create client_models.py**

Create `AtlasOS_BE/lib/client_models.py`:

```python
"""Pydantic models for client profiles and memories."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ClientIntegrations(BaseModel):
    asana_project_id: str | None = None
    google_ads_customer_id: str | None = None
    gsc_site_url: str | None = None
    gbp_location_id: str | None = None
    semrush_project_id: str | None = None
    callrail_account_id: str | None = None
    google_drive_folder_id: str | None = None
    google_calendar_id: str | None = None
    canva_brand_kit_id: str | None = None


class ClientCreate(BaseModel):
    name: str
    slug: str  # kebab-case; URL-safe client identifier
    industry: str | None = None
    account_manager: str | None = None
    contract_value: float | None = None
    integrations: ClientIntegrations = Field(default_factory=ClientIntegrations)


class ClientUpdate(BaseModel):
    name: str | None = None
    industry: str | None = None
    account_manager: str | None = None
    contract_value: float | None = None
    status: Literal["active", "at-risk", "churned"] | None = None
    integrations: ClientIntegrations | None = None


class ClientProfile(BaseModel):
    id: str
    name: str
    slug: str
    industry: str | None = None
    status: Literal["active", "at-risk", "churned"] = "active"
    account_manager: str | None = None
    contract_value: float | None = None
    authorized_users: list[str] = Field(default_factory=list)
    integrations: ClientIntegrations = Field(default_factory=ClientIntegrations)
    created_at: datetime | None = None


class MemoryWrite(BaseModel):
    client_id: str
    type: Literal["insight", "decision", "problem", "milestone", "context"]
    content: str
    agent_id: str = "manual"
    tags: list[str] = Field(default_factory=list)
    source: Literal["chat", "agent_run", "manual"] = "manual"


class MemorySearchRequest(BaseModel):
    client_id: str
    query: str
    top_k: int = 10
```

- [ ] **Step 2: Verify import works**

```bash
cd AtlasOS_BE
python -c "from lib.client_models import ClientCreate, MemoryWrite; print('OK')"
```

Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_BE/lib/client_models.py
git commit -m "feat: add client and memory Pydantic models"
```

---

## Task 4: Pinecone singleton

**Files:**
- Create: `AtlasOS_BE/lib/pinecone_client.py`

- [ ] **Step 1: Write failing test**

Create `AtlasOS_BE/tests/test_pinecone_client.py`:

```python
"""Unit tests for pinecone_client singleton."""
import os
from unittest.mock import MagicMock, patch


def test_get_index_returns_index():
    mock_index = MagicMock()
    mock_pc = MagicMock()
    mock_pc.Index.return_value = mock_index

    with patch("lib.pinecone_client._index", None), \
         patch("lib.pinecone_client.Pinecone", return_value=mock_pc):
        from lib.pinecone_client import get_index
        index = get_index()

    assert index is mock_index
    mock_pc.Index.assert_called_once_with(os.environ["PINECONE_INDEX_NAME"])


def test_get_index_reuses_singleton():
    mock_index = MagicMock()

    with patch("lib.pinecone_client._index", mock_index):
        from lib.pinecone_client import get_index
        result = get_index()

    assert result is mock_index
```

- [ ] **Step 2: Run — verify it fails**

```bash
cd AtlasOS_BE
pytest tests/test_pinecone_client.py -v
```

Expected: `ModuleNotFoundError` or `ImportError` — `pinecone_client` doesn't exist yet.

- [ ] **Step 3: Create pinecone_client.py**

Create `AtlasOS_BE/lib/pinecone_client.py`:

```python
"""Singleton Pinecone index handle for Atlas OS."""
import os

from pinecone import Pinecone

_index = None


def get_index():
    """Return the module-level Pinecone Index, creating it on first call."""
    global _index
    if _index is None:
        pc = Pinecone(api_key=os.environ["PINECONE_API_KEY"])
        _index = pc.Index(os.environ["PINECONE_INDEX_NAME"])
    return _index
```

- [ ] **Step 4: Run — verify tests pass**

```bash
cd AtlasOS_BE
pytest tests/test_pinecone_client.py -v
```

Expected: 2 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add AtlasOS_BE/lib/pinecone_client.py AtlasOS_BE/tests/test_pinecone_client.py
git commit -m "feat: add Pinecone singleton"
```

---

## Task 5: OpenAI embeddings wrapper

**Files:**
- Create: `AtlasOS_BE/lib/embeddings.py`

- [ ] **Step 1: Write failing test**

Create `AtlasOS_BE/tests/test_embeddings.py`:

```python
"""Unit tests for embeddings wrapper."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.mark.asyncio
async def test_embed_text_returns_vector():
    mock_response = MagicMock()
    mock_response.data = [MagicMock(embedding=[0.1] * 1536)]

    mock_client = AsyncMock()
    mock_client.embeddings.create = AsyncMock(return_value=mock_response)

    with patch("lib.embeddings._get_client", return_value=mock_client):
        from lib.embeddings import embed_text
        result = await embed_text("test content")

    assert len(result) == 1536
    assert result[0] == 0.1
    mock_client.embeddings.create.assert_awaited_once_with(
        model="text-embedding-3-small",
        input="test content",
    )


@pytest.mark.asyncio
async def test_embed_text_reuses_client():
    mock_response = MagicMock()
    mock_response.data = [MagicMock(embedding=[0.5] * 1536)]
    mock_client = AsyncMock()
    mock_client.embeddings.create = AsyncMock(return_value=mock_response)

    with patch("lib.embeddings._client", mock_client):
        from lib.embeddings import embed_text
        await embed_text("hello")
        await embed_text("world")

    assert mock_client.embeddings.create.await_count == 2
```

- [ ] **Step 2: Run — verify it fails**

```bash
cd AtlasOS_BE
pytest tests/test_embeddings.py -v
```

Expected: `ModuleNotFoundError` — `embeddings` doesn't exist yet.

- [ ] **Step 3: Create embeddings.py**

Create `AtlasOS_BE/lib/embeddings.py`:

```python
"""OpenAI text-embedding-3-small wrapper for Atlas OS."""
import os

from openai import AsyncOpenAI

_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(api_key=os.environ["OPENAI_API_KEY"])
    return _client


async def embed_text(text: str) -> list[float]:
    """Embed a string using text-embedding-3-small. Returns a 1536-dim vector."""
    client = _get_client()
    response = await client.embeddings.create(
        model="text-embedding-3-small",
        input=text,
    )
    return response.data[0].embedding
```

- [ ] **Step 4: Run — verify tests pass**

```bash
cd AtlasOS_BE
pytest tests/test_embeddings.py -v
```

Expected: 2 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add AtlasOS_BE/lib/embeddings.py AtlasOS_BE/tests/test_embeddings.py
git commit -m "feat: add OpenAI embeddings wrapper"
```

---

## Task 6: ClientRepo

**Files:**
- Create: `AtlasOS_BE/lib/client_repo.py`
- Create: `AtlasOS_BE/tests/test_client_repo.py`

- [ ] **Step 1: Write failing tests**

Create `AtlasOS_BE/tests/test_client_repo.py`:

```python
"""Unit tests for ClientRepo — all Firestore calls are mocked."""
import pytest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from lib.client_repo import ClientRepo
from lib.client_models import ClientCreate, ClientUpdate, ClientIntegrations


def _make_doc(doc_id: str, data: dict) -> MagicMock:
    doc = MagicMock()
    doc.id = doc_id
    doc.exists = True
    doc.to_dict.return_value = data
    return doc


def _make_query(*docs):
    async def _aiter():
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
    with patch("lib.client_repo.get_db", return_value=db):
        yield db


@pytest.mark.asyncio
async def test_create_client(mock_db):
    doc_ref = AsyncMock()
    doc_ref.id = "client-1"
    mock_db.collection.return_value.document.return_value = doc_ref

    repo = ClientRepo()
    payload = ClientCreate(name="Goldwater Thompson", slug="goldwater-thompson")
    result = await repo.create(payload, user_id="user-1")

    assert result["id"] == "client-1"
    assert result["name"] == "Goldwater Thompson"
    assert result["slug"] == "goldwater-thompson"
    assert result["status"] == "active"
    assert "user-1" in result["authorized_users"]
    doc_ref.set.assert_awaited_once()


@pytest.mark.asyncio
async def test_list_for_user_returns_clients(mock_db):
    now = datetime.now(timezone.utc)
    doc = _make_doc("client-1", {
        "name": "Goldwater Thompson", "slug": "goldwater-thompson",
        "status": "active", "authorized_users": ["user-1"],
        "integrations": {}, "created_at": now,
    })
    query = _make_query(doc)
    mock_db.collection.return_value.where.return_value = query
    query.order_by.return_value = query

    repo = ClientRepo()
    results = await repo.list_for_user("user-1")

    assert len(results) == 1
    assert results[0]["name"] == "Goldwater Thompson"


@pytest.mark.asyncio
async def test_get_client_authorized(mock_db):
    doc = _make_doc("client-1", {
        "name": "Goldwater Thompson", "slug": "goldwater-thompson",
        "status": "active", "authorized_users": ["user-1"], "integrations": {},
    })
    mock_db.collection.return_value.document.return_value.get = AsyncMock(return_value=doc)

    repo = ClientRepo()
    result = await repo.get("client-1", "user-1")

    assert result is not None
    assert result["id"] == "client-1"


@pytest.mark.asyncio
async def test_get_client_not_authorized(mock_db):
    doc = _make_doc("client-1", {
        "name": "Goldwater Thompson", "slug": "goldwater-thompson",
        "authorized_users": ["other-user"], "integrations": {},
    })
    mock_db.collection.return_value.document.return_value.get = AsyncMock(return_value=doc)

    repo = ClientRepo()
    result = await repo.get("client-1", "user-1")

    assert result is None


@pytest.mark.asyncio
async def test_get_client_not_found(mock_db):
    doc = MagicMock()
    doc.exists = False
    mock_db.collection.return_value.document.return_value.get = AsyncMock(return_value=doc)

    repo = ClientRepo()
    result = await repo.get("nonexistent", "user-1")

    assert result is None


@pytest.mark.asyncio
async def test_assert_access_true(mock_db):
    doc = _make_doc("client-1", {
        "name": "Test", "slug": "test",
        "authorized_users": ["user-1"], "integrations": {},
    })
    mock_db.collection.return_value.document.return_value.get = AsyncMock(return_value=doc)

    repo = ClientRepo()
    assert await repo.assert_access("client-1", "user-1") is True


@pytest.mark.asyncio
async def test_assert_access_false(mock_db):
    doc = MagicMock()
    doc.exists = False
    mock_db.collection.return_value.document.return_value.get = AsyncMock(return_value=doc)

    repo = ClientRepo()
    assert await repo.assert_access("client-1", "user-1") is False
```

- [ ] **Step 2: Run — verify tests fail**

```bash
cd AtlasOS_BE
pytest tests/test_client_repo.py -v
```

Expected: `ModuleNotFoundError` — `client_repo` doesn't exist yet.

- [ ] **Step 3: Create client_repo.py**

Create `AtlasOS_BE/lib/client_repo.py`:

```python
"""Firestore CRUD for the `clients` collection."""
from datetime import datetime, timezone
from typing import Any

from lib.client_models import ClientCreate, ClientUpdate
from lib.firestore import get_db

_CLIENTS = "clients"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _doc_to_dict(doc: Any) -> dict:
    data = doc.to_dict() or {}
    data["id"] = doc.id
    return data


class ClientRepo:
    async def create(self, payload: ClientCreate, user_id: str) -> dict:
        db = get_db()
        doc_ref = db.collection(_CLIENTS).document()
        data: dict = {
            "name": payload.name,
            "slug": payload.slug,
            "industry": payload.industry,
            "status": "active",
            "account_manager": payload.account_manager,
            "contract_value": payload.contract_value,
            "authorized_users": [user_id],
            "integrations": payload.integrations.model_dump(),
            "created_at": _now(),
        }
        await doc_ref.set(data)
        return {"id": doc_ref.id, **data}

    async def list_for_user(self, user_id: str) -> list[dict]:
        db = get_db()
        query = (
            db.collection(_CLIENTS)
            .where("authorized_users", "array_contains", user_id)
            .order_by("created_at", direction="DESCENDING")
        )
        return [_doc_to_dict(doc) async for doc in query.stream()]

    async def get(self, client_id: str, user_id: str) -> dict | None:
        db = get_db()
        doc = await db.collection(_CLIENTS).document(client_id).get()
        if not doc.exists:
            return None
        data = doc.to_dict() or {}
        if user_id not in (data.get("authorized_users") or []):
            return None
        return _doc_to_dict(doc)

    async def update(self, client_id: str, payload: ClientUpdate, user_id: str) -> dict | None:
        if not await self.assert_access(client_id, user_id):
            return None
        db = get_db()
        updates = {k: v for k, v in payload.model_dump(exclude_none=True).items()}
        if "integrations" in updates and hasattr(payload.integrations, "model_dump"):
            updates["integrations"] = payload.integrations.model_dump()
        await db.collection(_CLIENTS).document(client_id).update(updates)
        return await self.get(client_id, user_id)

    async def assert_access(self, client_id: str, user_id: str) -> bool:
        return (await self.get(client_id, user_id)) is not None
```

- [ ] **Step 4: Run — verify tests pass**

```bash
cd AtlasOS_BE
pytest tests/test_client_repo.py -v
```

Expected: 7 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add AtlasOS_BE/lib/client_repo.py AtlasOS_BE/tests/test_client_repo.py
git commit -m "feat: add ClientRepo with Firestore CRUD"
```

---

## Task 7: MemoryService

**Files:**
- Create: `AtlasOS_BE/lib/memory_service.py`
- Create: `AtlasOS_BE/tests/test_memory_service.py`

- [ ] **Step 1: Write failing tests**

Create `AtlasOS_BE/tests/test_memory_service.py`:

```python
"""Unit tests for MemoryService — Firestore, Pinecone, and embeddings are mocked."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from lib.memory_service import MemoryService
from lib.client_models import MemoryWrite


@pytest.fixture
def mock_db():
    db = MagicMock()
    with patch("lib.memory_service.get_db", return_value=db):
        yield db


@pytest.fixture
def mock_index():
    index = MagicMock()
    with patch("lib.memory_service.get_index", return_value=index):
        yield index


@pytest.fixture
def mock_embed():
    with patch("lib.memory_service.embed_text", new_callable=AsyncMock) as m:
        m.return_value = [0.1] * 1536
        yield m


@pytest.mark.asyncio
async def test_write_memory_persists_to_firestore(mock_db, mock_index, mock_embed):
    doc_ref = AsyncMock()
    doc_ref.id = "mem-1"
    (mock_db.collection.return_value
     .document.return_value
     .collection.return_value
     .document.return_value) = doc_ref

    svc = MemoryService()
    payload = MemoryWrite(
        client_id="client-1",
        type="insight",
        content="Client is behind on content approvals.",
        tags=["approvals"],
    )
    result = await svc.write(payload)

    assert result["id"] == "mem-1"
    assert result["content"] == "Client is behind on content approvals."
    assert result["client_id"] == "client-1"
    doc_ref.set.assert_awaited_once()


@pytest.mark.asyncio
async def test_write_memory_embeds_and_upserts_to_pinecone(mock_db, mock_index, mock_embed):
    doc_ref = AsyncMock()
    doc_ref.id = "mem-1"
    (mock_db.collection.return_value
     .document.return_value
     .collection.return_value
     .document.return_value) = doc_ref

    svc = MemoryService()
    payload = MemoryWrite(client_id="client-1", type="insight", content="Some insight.")
    await svc.write(payload)

    mock_embed.assert_awaited_once_with("Some insight.")
    mock_index.upsert.assert_called_once()
    vector = mock_index.upsert.call_args.kwargs["vectors"][0]
    assert vector["id"] == "mem-1"
    assert vector["values"] == [0.1] * 1536
    assert vector["metadata"]["client_id"] == "client-1"
    assert vector["metadata"]["memory_type"] == "insight"


@pytest.mark.asyncio
async def test_search_returns_memories_by_semantic_similarity(mock_db, mock_index, mock_embed):
    match = MagicMock()
    match.id = "mem-1"
    match.score = 0.92
    match.metadata = {"firestore_id": "mem-1", "client_id": "client-1"}
    mock_index.query.return_value.matches = [match]

    mem_doc = MagicMock()
    mem_doc.exists = True
    mem_doc.id = "mem-1"
    mem_doc.to_dict.return_value = {
        "client_id": "client-1", "type": "insight",
        "content": "Client is behind on approvals.",
        "agent_id": "manual", "tags": ["approvals"], "source": "manual",
    }
    (mock_db.collection.return_value
     .document.return_value
     .collection.return_value
     .document.return_value
     .get) = AsyncMock(return_value=mem_doc)

    svc = MemoryService()
    results = await svc.search("client-1", "approval delays", top_k=5)

    assert len(results) == 1
    assert results[0]["content"] == "Client is behind on approvals."
    assert results[0]["score"] == 0.92
    mock_embed.assert_awaited_once_with("approval delays")
    mock_index.query.assert_called_once_with(
        vector=[0.1] * 1536,
        top_k=5,
        filter={"client_id": {"$eq": "client-1"}},
        include_metadata=True,
    )


@pytest.mark.asyncio
async def test_search_returns_empty_when_no_pinecone_matches(mock_db, mock_index, mock_embed):
    mock_index.query.return_value.matches = []

    svc = MemoryService()
    results = await svc.search("client-1", "some query")

    assert results == []
    mock_db.collection.assert_not_called()
```

- [ ] **Step 2: Run — verify tests fail**

```bash
cd AtlasOS_BE
pytest tests/test_memory_service.py -v
```

Expected: `ModuleNotFoundError` — `memory_service` doesn't exist yet.

- [ ] **Step 3: Create memory_service.py**

Create `AtlasOS_BE/lib/memory_service.py`:

```python
"""Write and search client memories across Firestore and Pinecone."""
from datetime import datetime, timezone
from typing import Any

from lib.client_models import MemoryWrite
from lib.embeddings import embed_text
from lib.firestore import get_db
from lib.pinecone_client import get_index

_CLIENTS = "clients"
_MEMORIES = "memories"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _doc_to_dict(doc: Any) -> dict:
    data = doc.to_dict() or {}
    data["id"] = doc.id
    return data


class MemoryService:
    async def write(self, payload: MemoryWrite) -> dict:
        """Write memory to Firestore, then embed and upsert to Pinecone."""
        db = get_db()
        doc_ref = (
            db.collection(_CLIENTS)
            .document(payload.client_id)
            .collection(_MEMORIES)
            .document()
        )
        now = _now()
        data: dict = {
            "client_id": payload.client_id,
            "type": payload.type,
            "content": payload.content,
            "agent_id": payload.agent_id,
            "tags": payload.tags,
            "source": payload.source,
            "created_at": now,
        }
        await doc_ref.set(data)

        embedding = await embed_text(payload.content)
        get_index().upsert(
            vectors=[{
                "id": doc_ref.id,
                "values": embedding,
                "metadata": {
                    "firestore_id": doc_ref.id,
                    "client_id": payload.client_id,
                    "agent_id": payload.agent_id,
                    "memory_type": payload.type,
                    "tags": payload.tags,
                    "created_at": now.isoformat(),
                },
            }]
        )
        return {"id": doc_ref.id, **data}

    async def list_for_client(self, client_id: str, limit: int = 50) -> list[dict]:
        """Return most recent memories for a client, newest first."""
        db = get_db()
        query = (
            db.collection(_CLIENTS)
            .document(client_id)
            .collection(_MEMORIES)
            .order_by("created_at", direction="DESCENDING")
            .limit(limit)
        )
        return [_doc_to_dict(doc) async for doc in query.stream()]

    async def search(self, client_id: str, query: str, top_k: int = 10) -> list[dict]:
        """Semantic search: embed query → Pinecone (filtered by client_id) → Firestore fetch."""
        embedding = await embed_text(query)
        results = get_index().query(
            vector=embedding,
            top_k=top_k,
            filter={"client_id": {"$eq": client_id}},
            include_metadata=True,
        )
        if not results.matches:
            return []

        db = get_db()
        memories: list[dict] = []
        for match in results.matches:
            memory_id = match.metadata.get("firestore_id", match.id)
            doc = await (
                db.collection(_CLIENTS)
                .document(client_id)
                .collection(_MEMORIES)
                .document(memory_id)
                .get()
            )
            if doc.exists:
                mem = _doc_to_dict(doc)
                mem["score"] = match.score
                memories.append(mem)
        return memories
```

- [ ] **Step 4: Run — verify tests pass**

```bash
cd AtlasOS_BE
pytest tests/test_memory_service.py -v
```

Expected: 4 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add AtlasOS_BE/lib/memory_service.py AtlasOS_BE/tests/test_memory_service.py
git commit -m "feat: add MemoryService with Firestore write and Pinecone semantic search"
```

---

## Task 8: Clients API routes

**Files:**
- Create: `AtlasOS_BE/api/routes/clients.py`
- Create: `AtlasOS_BE/tests/test_client_routes.py`

- [ ] **Step 1: Write failing route tests**

Create `AtlasOS_BE/tests/test_client_routes.py`:

```python
"""Route tests for /clients — ClientRepo is mocked."""
import pytest
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient, ASGITransport
from api.main import app


@pytest.fixture
def mock_auth():
    with patch("api.dependencies.firebase_auth.verify_id_token", return_value={"uid": "user-1"}):
        yield


@pytest.fixture
def mock_repo():
    with patch("api.routes.clients.ClientRepo") as MockRepo:
        instance = AsyncMock()
        MockRepo.return_value = instance
        yield instance


@pytest.mark.asyncio
async def test_create_client(mock_auth, mock_repo):
    mock_repo.create.return_value = {
        "id": "client-1", "name": "Goldwater Thompson",
        "slug": "goldwater-thompson", "status": "active",
        "authorized_users": ["user-1"], "integrations": {},
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post(
            "/clients",
            json={"name": "Goldwater Thompson", "slug": "goldwater-thompson"},
            headers={"Authorization": "Bearer test-token"},
        )
    assert resp.status_code == 201
    assert resp.json()["name"] == "Goldwater Thompson"


@pytest.mark.asyncio
async def test_list_clients(mock_auth, mock_repo):
    mock_repo.list_for_user.return_value = [
        {"id": "client-1", "name": "Goldwater Thompson", "slug": "goldwater-thompson",
         "status": "active", "integrations": {}},
    ]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/clients", headers={"Authorization": "Bearer test-token"})
    assert resp.status_code == 200
    assert len(resp.json()) == 1


@pytest.mark.asyncio
async def test_get_client_not_found(mock_auth, mock_repo):
    mock_repo.get.return_value = None
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/clients/missing", headers={"Authorization": "Bearer test-token"})
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_update_client(mock_auth, mock_repo):
    mock_repo.update.return_value = {
        "id": "client-1", "name": "Updated Name", "slug": "goldwater-thompson",
        "status": "at-risk", "integrations": {},
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.patch(
            "/clients/client-1",
            json={"status": "at-risk"},
            headers={"Authorization": "Bearer test-token"},
        )
    assert resp.status_code == 200
    assert resp.json()["status"] == "at-risk"
```

- [ ] **Step 2: Run — verify tests fail**

```bash
cd AtlasOS_BE
pytest tests/test_client_routes.py -v
```

Expected: errors — router not registered yet.

- [ ] **Step 3: Create clients.py route**

Create `AtlasOS_BE/api/routes/clients.py`:

```python
"""Client profile CRUD routes."""
from fastapi import APIRouter, Depends, HTTPException

from api.dependencies import get_current_user
from lib.client_models import ClientCreate, ClientUpdate
from lib.client_repo import ClientRepo

router = APIRouter(prefix="/clients", tags=["clients"])


@router.post("", status_code=201)
async def create_client(
    payload: ClientCreate,
    user_id: str = Depends(get_current_user),
) -> dict:
    return await ClientRepo().create(payload, user_id)


@router.get("")
async def list_clients(
    user_id: str = Depends(get_current_user),
) -> list[dict]:
    return await ClientRepo().list_for_user(user_id)


@router.get("/{client_id}")
async def get_client(
    client_id: str,
    user_id: str = Depends(get_current_user),
) -> dict:
    client = await ClientRepo().get(client_id, user_id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    return client


@router.patch("/{client_id}")
async def update_client(
    client_id: str,
    payload: ClientUpdate,
    user_id: str = Depends(get_current_user),
) -> dict:
    client = await ClientRepo().update(client_id, payload, user_id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    return client
```

- [ ] **Step 4: Register router in main.py**

Add to `AtlasOS_BE/api/main.py` — import the clients router and include it. Find the existing `from api.routes import chat, seo_brief` line and add `clients`:

```python
from api.routes import chat, clients, seo_brief
```

Find the `app.include_router(chat.router)` line and add below it:

```python
app.include_router(clients.router)
```

- [ ] **Step 5: Run — verify tests pass**

```bash
cd AtlasOS_BE
pytest tests/test_client_routes.py -v
```

Expected: 4 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add AtlasOS_BE/api/routes/clients.py AtlasOS_BE/tests/test_client_routes.py AtlasOS_BE/api/main.py
git commit -m "feat: add /clients CRUD routes"
```

---

## Task 9: Memories API routes

**Files:**
- Create: `AtlasOS_BE/api/routes/memories.py`
- Create: `AtlasOS_BE/tests/test_memory_routes.py`

- [ ] **Step 1: Write failing route tests**

Create `AtlasOS_BE/tests/test_memory_routes.py`:

```python
"""Route tests for /memories — MemoryService and ClientRepo are mocked."""
import pytest
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient, ASGITransport
from api.main import app


@pytest.fixture
def mock_auth():
    with patch("api.dependencies.firebase_auth.verify_id_token", return_value={"uid": "user-1"}):
        yield


@pytest.fixture
def mock_svc():
    with patch("api.routes.memories.MemoryService") as MockSvc:
        instance = AsyncMock()
        MockSvc.return_value = instance
        yield instance


@pytest.fixture
def mock_access_ok():
    with patch("api.routes.memories.ClientRepo") as MockRepo:
        instance = AsyncMock()
        instance.assert_access.return_value = True
        MockRepo.return_value = instance
        yield instance


@pytest.fixture
def mock_access_denied():
    with patch("api.routes.memories.ClientRepo") as MockRepo:
        instance = AsyncMock()
        instance.assert_access.return_value = False
        MockRepo.return_value = instance
        yield instance


@pytest.mark.asyncio
async def test_write_memory(mock_auth, mock_svc, mock_access_ok):
    mock_svc.write.return_value = {
        "id": "mem-1", "client_id": "client-1", "type": "insight",
        "content": "Client is behind.", "agent_id": "manual",
        "tags": [], "source": "manual",
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post(
            "/memories",
            json={"client_id": "client-1", "type": "insight", "content": "Client is behind."},
            headers={"Authorization": "Bearer test-token"},
        )
    assert resp.status_code == 201
    assert resp.json()["id"] == "mem-1"


@pytest.mark.asyncio
async def test_write_memory_access_denied(mock_auth, mock_svc, mock_access_denied):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post(
            "/memories",
            json={"client_id": "other-client", "type": "insight", "content": "x"},
            headers={"Authorization": "Bearer test-token"},
        )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_list_memories(mock_auth, mock_svc, mock_access_ok):
    mock_svc.list_for_client.return_value = [
        {"id": "mem-1", "client_id": "client-1", "type": "insight",
         "content": "Some insight.", "agent_id": "manual", "tags": [], "source": "manual"},
    ]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get(
            "/memories/client/client-1",
            headers={"Authorization": "Bearer test-token"},
        )
    assert resp.status_code == 200
    assert len(resp.json()) == 1


@pytest.mark.asyncio
async def test_search_memories(mock_auth, mock_svc, mock_access_ok):
    mock_svc.search.return_value = [
        {"id": "mem-1", "content": "Behind on approvals.", "score": 0.91},
    ]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post(
            "/memories/search",
            json={"client_id": "client-1", "query": "approval delays", "top_k": 5},
            headers={"Authorization": "Bearer test-token"},
        )
    assert resp.status_code == 200
    assert resp.json()[0]["score"] == 0.91
```

- [ ] **Step 2: Run — verify tests fail**

```bash
cd AtlasOS_BE
pytest tests/test_memory_routes.py -v
```

Expected: errors — router not registered yet.

- [ ] **Step 3: Create memories.py route**

Create `AtlasOS_BE/api/routes/memories.py`:

```python
"""Memory write and search routes."""
from fastapi import APIRouter, Depends, HTTPException

from api.dependencies import get_current_user
from lib.client_models import MemorySearchRequest, MemoryWrite
from lib.client_repo import ClientRepo
from lib.memory_service import MemoryService

router = APIRouter(prefix="/memories", tags=["memories"])


@router.post("", status_code=201)
async def write_memory(
    payload: MemoryWrite,
    user_id: str = Depends(get_current_user),
) -> dict:
    if not await ClientRepo().assert_access(payload.client_id, user_id):
        raise HTTPException(status_code=403, detail="Access denied")
    return await MemoryService().write(payload)


@router.get("/client/{client_id}")
async def list_memories(
    client_id: str,
    limit: int = 50,
    user_id: str = Depends(get_current_user),
) -> list[dict]:
    if not await ClientRepo().assert_access(client_id, user_id):
        raise HTTPException(status_code=403, detail="Access denied")
    return await MemoryService().list_for_client(client_id, limit=limit)


@router.post("/search")
async def search_memories(
    payload: MemorySearchRequest,
    user_id: str = Depends(get_current_user),
) -> list[dict]:
    if not await ClientRepo().assert_access(payload.client_id, user_id):
        raise HTTPException(status_code=403, detail="Access denied")
    return await MemoryService().search(payload.client_id, payload.query, top_k=payload.top_k)
```

- [ ] **Step 4: Register router in main.py**

Update the import line in `AtlasOS_BE/api/main.py`:

```python
from api.routes import chat, clients, memories, seo_brief
```

Add below `app.include_router(clients.router)`:

```python
app.include_router(memories.router)
```

- [ ] **Step 5: Run — verify all tests pass**

```bash
cd AtlasOS_BE
pytest tests/ -v --tb=short
```

Expected: all tests PASS including new memory route tests.

- [ ] **Step 6: Commit**

```bash
git add AtlasOS_BE/api/routes/memories.py AtlasOS_BE/tests/test_memory_routes.py AtlasOS_BE/api/main.py
git commit -m "feat: add /memories write, list, and semantic search routes"
```

---

## Task 10: Frontend TypeScript models

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/models/client.model.ts`
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/models/memory.model.ts`

- [ ] **Step 1: Create client.model.ts**

```typescript
export interface ClientIntegrations {
  asana_project_id?: string;
  google_ads_customer_id?: string;
  gsc_site_url?: string;
  gbp_location_id?: string;
  semrush_project_id?: string;
  callrail_account_id?: string;
  google_drive_folder_id?: string;
  google_calendar_id?: string;
  canva_brand_kit_id?: string;
}

export type ClientStatus = 'active' | 'at-risk' | 'churned';

export interface Client {
  id: string;
  name: string;
  slug: string;
  industry?: string;
  status: ClientStatus;
  accountManager?: string;
  contractValue?: number;
  integrations: ClientIntegrations;
  createdAt?: string;
}
```

- [ ] **Step 2: Create memory.model.ts**

```typescript
export type MemoryType = 'insight' | 'decision' | 'problem' | 'milestone' | 'context';
export type MemorySource = 'chat' | 'agent_run' | 'manual';

export interface Memory {
  id: string;
  clientId: string;
  type: MemoryType;
  content: string;
  agentId: string;
  tags: string[];
  source: MemorySource;
  createdAt?: string;
  score?: number;
}

export interface MemoryWritePayload {
  client_id: string;
  type: MemoryType;
  content: string;
  agent_id?: string;
  tags?: string[];
  source?: MemorySource;
}
```

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/
git commit -m "feat: add Client and Memory TypeScript models"
```

---

## Task 11: ClientService

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/services/client.service.ts`

- [ ] **Step 1: Create client.service.ts**

```typescript
import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { map, Observable } from 'rxjs';
import { environment } from '@/environments/environment';
import type { Client, ClientIntegrations, ClientStatus } from '../models/client.model';
import type { Memory, MemoryWritePayload } from '../models/memory.model';

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function mapClient(raw: Record<string, any>): Client {
  return {
    id: String(raw['id'] ?? ''),
    name: String(raw['name'] ?? ''),
    slug: String(raw['slug'] ?? ''),
    industry: raw['industry'] ?? undefined,
    status: (raw['status'] ?? 'active') as ClientStatus,
    accountManager: raw['account_manager'] ?? undefined,
    contractValue: raw['contract_value'] ?? undefined,
    integrations: (raw['integrations'] ?? {}) as ClientIntegrations,
    createdAt: raw['created_at'] ?? undefined,
  };
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function mapMemory(raw: Record<string, any>): Memory {
  return {
    id: String(raw['id'] ?? ''),
    clientId: String(raw['client_id'] ?? ''),
    type: raw['type'],
    content: String(raw['content'] ?? ''),
    agentId: String(raw['agent_id'] ?? ''),
    tags: Array.isArray(raw['tags']) ? raw['tags'] : [],
    source: raw['source'] ?? 'manual',
    createdAt: raw['created_at'] ?? undefined,
    score: raw['score'] ?? undefined,
  };
}

@Injectable({ providedIn: 'root' })
export class ClientService {
  private http = inject(HttpClient);
  private base = `${environment.apiBaseUrl}/clients`;
  private memoriesBase = `${environment.apiBaseUrl}/memories`;

  list(): Observable<Client[]> {
    return this.http
      .get<Record<string, unknown>[]>(this.base)
      .pipe(map((rows) => rows.map(mapClient)));
  }

  get(id: string): Observable<Client> {
    return this.http
      .get<Record<string, unknown>>(`${this.base}/${id}`)
      .pipe(map(mapClient));
  }

  create(payload: {
    name: string;
    slug: string;
    industry?: string;
    account_manager?: string;
    contract_value?: number;
    integrations?: ClientIntegrations;
  }): Observable<Client> {
    return this.http
      .post<Record<string, unknown>>(this.base, payload)
      .pipe(map(mapClient));
  }

  update(
    id: string,
    payload: Partial<{
      name: string;
      industry: string;
      account_manager: string;
      contract_value: number;
      status: ClientStatus;
      integrations: ClientIntegrations;
    }>,
  ): Observable<Client> {
    return this.http
      .patch<Record<string, unknown>>(`${this.base}/${id}`, payload)
      .pipe(map(mapClient));
  }

  listMemories(clientId: string, limit = 50): Observable<Memory[]> {
    return this.http
      .get<Record<string, unknown>[]>(
        `${this.memoriesBase}/client/${clientId}?limit=${limit}`,
      )
      .pipe(map((rows) => rows.map(mapMemory)));
  }

  searchMemories(clientId: string, query: string, topK = 10): Observable<Memory[]> {
    return this.http
      .post<Record<string, unknown>[]>(`${this.memoriesBase}/search`, {
        client_id: clientId,
        query,
        top_k: topK,
      })
      .pipe(map((rows) => rows.map(mapMemory)));
  }

  writeMemory(payload: MemoryWritePayload): Observable<Memory> {
    return this.http
      .post<Record<string, unknown>>(this.memoriesBase, payload)
      .pipe(map(mapMemory));
  }
}
```

- [ ] **Step 2: Verify build**

```bash
cd AtlasOS_FE/atlas-web
npx ng build --configuration=development 2>&1 | grep -E "error|Error" | head -20
```

Expected: no TypeScript errors related to client.service.ts.

- [ ] **Step 3: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/
git commit -m "feat: add ClientService with HTTP client and snake_case mappers"
```

---

## Task 12: ClientCard component

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/components/client-card/client-card.ts`

- [ ] **Step 1: Create client-card.ts**

```typescript
import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { RouterLink } from '@angular/router';
import { MatIconModule } from '@angular/material/icon';
import type { Client } from '../../models/client.model';

@Component({
  selector: 'client-card',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterLink, MatIconModule],
  template: `
    <a
      [routerLink]="['/admin/clients', client().id]"
      class="block rounded-xl border border-neutral-200 bg-white p-5 transition-colors hover:border-blue-400 dark:border-neutral-700 dark:bg-neutral-900 dark:hover:border-blue-500"
    >
      <div class="flex items-start justify-between gap-3">
        <div class="min-w-0">
          <div class="truncate text-base font-semibold leading-tight">
            {{ client().name }}
          </div>
          <div class="mt-1 text-sm text-neutral-500 dark:text-neutral-400">
            {{ client().industry ?? 'No industry set' }}
          </div>
        </div>
        <span
          class="shrink-0 rounded-full border px-2 py-0.5 text-xs font-semibold"
          [class]="statusClass()"
        >
          {{ client().status }}
        </span>
      </div>
      <div class="mt-4 flex items-center gap-4 text-xs text-neutral-400 dark:text-neutral-500">
        @if (client().accountManager) {
          <span class="flex items-center gap-1">
            <mat-icon class="!h-3 !w-3 !text-xs">person</mat-icon>
            {{ client().accountManager }}
          </span>
        }
        @if (client().contractValue) {
          <span>${{ client().contractValue!.toLocaleString() }}/yr</span>
        }
      </div>
    </a>
  `,
})
export class ClientCard {
  client = input.required<Client>();

  statusClass = computed(() => {
    const map: Record<string, string> = {
      'active': 'border-green-300 bg-green-50 text-green-700 dark:border-green-700 dark:bg-green-950 dark:text-green-400',
      'at-risk': 'border-amber-300 bg-amber-50 text-amber-700 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-400',
      'churned': 'border-red-300 bg-red-50 text-red-700 dark:border-red-700 dark:bg-red-950 dark:text-red-400',
    };
    return map[this.client().status] ?? map['active'];
  });
}
```

- [ ] **Step 2: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/components/client-card/
git commit -m "feat: add ClientCard component"
```

---

## Task 13: ClientForm component

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/components/client-form/client-form.ts`

- [ ] **Step 1: Create client-form.ts**

```typescript
import {
  ChangeDetectionStrategy,
  Component,
  inject,
  input,
  OnInit,
  output,
  signal,
} from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import type { Client } from '../../models/client.model';

@Component({
  selector: 'client-form',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    ReactiveFormsModule,
    MatFormFieldModule,
    MatInputModule,
    MatButtonModule,
    MatSelectModule,
  ],
  template: `
    <form [formGroup]="form" (ngSubmit)="submit()" class="flex flex-col gap-4">
      <mat-form-field>
        <mat-label>Client name</mat-label>
        <input matInput formControlName="name" placeholder="Goldwater Thompson" />
      </mat-form-field>

      <mat-form-field>
        <mat-label>Slug</mat-label>
        <input matInput formControlName="slug" placeholder="goldwater-thompson" />
        <mat-hint>Lowercase, hyphens only. URL-safe identifier for the client.</mat-hint>
      </mat-form-field>

      <mat-form-field>
        <mat-label>Industry</mat-label>
        <input matInput formControlName="industry" placeholder="Legal" />
      </mat-form-field>

      <mat-form-field>
        <mat-label>Account manager</mat-label>
        <input matInput formControlName="account_manager" placeholder="Dale" />
      </mat-form-field>

      <mat-form-field>
        <mat-label>Contract value (annual)</mat-label>
        <input matInput type="number" formControlName="contract_value" placeholder="12000" />
      </mat-form-field>

      @if (existing()) {
        <mat-form-field>
          <mat-label>Status</mat-label>
          <mat-select formControlName="status">
            <mat-option value="active">Active</mat-option>
            <mat-option value="at-risk">At Risk</mat-option>
            <mat-option value="churned">Churned</mat-option>
          </mat-select>
        </mat-form-field>
      }

      <div class="flex justify-end gap-3 pt-2">
        <button type="button" mat-button (click)="cancelled.emit()">Cancel</button>
        <button
          type="submit"
          mat-flat-button
          color="primary"
          [disabled]="form.invalid || saving()"
        >
          {{ saving() ? 'Saving…' : existing() ? 'Save changes' : 'Create client' }}
        </button>
      </div>
    </form>
  `,
})
export class ClientForm implements OnInit {
  existing = input<Client | null>(null);
  saved = output<Record<string, unknown>>();
  cancelled = output<void>();

  saving = signal(false);

  private fb = inject(FormBuilder);

  form = this.fb.nonNullable.group({
    name: ['', Validators.required],
    slug: ['', [Validators.required, Validators.pattern(/^[a-z0-9-]+$/)]],
    industry: [''],
    account_manager: [''],
    contract_value: [null as number | null],
    status: ['active'],
  });

  ngOnInit(): void {
    const c = this.existing();
    if (c) {
      this.form.patchValue({
        name: c.name,
        slug: c.slug,
        industry: c.industry ?? '',
        account_manager: c.accountManager ?? '',
        contract_value: c.contractValue ?? null,
        status: c.status,
      });
    }
  }

  submit(): void {
    if (this.form.invalid) return;
    this.saving.set(true);
    const raw = this.form.getRawValue();
    const payload: Record<string, unknown> = {
      name: raw.name,
      slug: raw.slug,
    };
    if (raw.industry) payload['industry'] = raw.industry;
    if (raw.account_manager) payload['account_manager'] = raw.account_manager;
    if (raw.contract_value != null) payload['contract_value'] = raw.contract_value;
    if (this.existing()) payload['status'] = raw.status;
    this.saved.emit(payload);
    this.saving.set(false);
  }
}
```

- [ ] **Step 2: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/components/client-form/
git commit -m "feat: add ClientForm reactive form component"
```

---

## Task 14: MemoryTimeline component

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/components/memory-timeline/memory-timeline.ts`

- [ ] **Step 1: Create memory-timeline.ts**

```typescript
import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { DatePipe } from '@angular/common';
import { MatIconModule } from '@angular/material/icon';
import type { Memory, MemoryType } from '../../models/memory.model';

const TYPE_ICON: Record<MemoryType, string> = {
  insight: 'lightbulb',
  decision: 'check_circle',
  problem: 'warning',
  milestone: 'flag',
  context: 'info',
};

const TYPE_COLOR: Record<MemoryType, string> = {
  insight: 'text-blue-500 dark:text-blue-400',
  decision: 'text-green-500 dark:text-green-400',
  problem: 'text-amber-500 dark:text-amber-400',
  milestone: 'text-purple-500 dark:text-purple-400',
  context: 'text-neutral-400 dark:text-neutral-500',
};

@Component({
  selector: 'memory-timeline',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DatePipe, MatIconModule],
  template: `
    <div class="flex flex-col gap-0">
      @for (memory of memories(); track memory.id) {
        <div class="flex gap-4 pb-6 last:pb-0">
          <!-- Icon column -->
          <div class="flex flex-col items-center gap-1">
            <div
              class="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-neutral-100 dark:bg-neutral-800"
            >
              <mat-icon class="!h-4 !w-4 !text-base" [class]="iconColor(memory.type)">
                {{ iconFor(memory.type) }}
              </mat-icon>
            </div>
            <div class="w-px flex-1 bg-neutral-200 dark:bg-neutral-700"></div>
          </div>
          <!-- Content column -->
          <div class="min-w-0 flex-1 pb-2">
            <div class="flex items-center gap-2">
              <span class="text-xs font-semibold uppercase tracking-wide text-neutral-400">
                {{ memory.type }}
              </span>
              <span class="text-xs text-neutral-300 dark:text-neutral-600">·</span>
              <span class="text-xs text-neutral-400">
                {{ memory.createdAt | date: 'MMM d, y' }}
              </span>
              <span class="text-xs text-neutral-300 dark:text-neutral-600">·</span>
              <span class="text-xs text-neutral-400">{{ memory.agentId }}</span>
            </div>
            <p class="mt-1 text-sm leading-relaxed text-neutral-800 dark:text-neutral-200">
              {{ memory.content }}
            </p>
            @if (memory.tags.length) {
              <div class="mt-2 flex flex-wrap gap-1">
                @for (tag of memory.tags; track tag) {
                  <span
                    class="rounded-full border border-neutral-200 bg-neutral-50 px-2 py-0.5 text-xs text-neutral-500 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-400"
                  >
                    {{ tag }}
                  </span>
                }
              </div>
            }
          </div>
        </div>
      } @empty {
        <p class="text-sm text-neutral-400 dark:text-neutral-500">
          No memories yet. Memories are written automatically as agents interact with this client.
        </p>
      }
    </div>
  `,
})
export class MemoryTimeline {
  memories = input.required<Memory[]>();

  iconFor(type: MemoryType): string {
    return TYPE_ICON[type] ?? 'info';
  }

  iconColor(type: MemoryType): string {
    return TYPE_COLOR[type] ?? TYPE_COLOR['context'];
  }
}
```

- [ ] **Step 2: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/components/memory-timeline/
git commit -m "feat: add MemoryTimeline component"
```

---

## Task 15: ClientList feature

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/features/client-list.ts`

- [ ] **Step 1: Create client-list.ts**

```typescript
import {
  ChangeDetectionStrategy,
  Component,
  inject,
  OnInit,
  signal,
} from '@angular/core';
import { Router } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatDialogModule, MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { ClientService } from '../services/client.service';
import { ClientCard } from '../components/client-card/client-card';
import { ClientForm } from '../components/client-form/client-form';
import type { Client } from '../models/client.model';

@Component({
  selector: 'client-list',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [MatButtonModule, MatIconModule, ClientCard],
  template: `
    <div class="p-6">
      <div class="mb-6 flex items-center justify-between">
        <div>
          <h1 class="text-2xl font-bold">Clients</h1>
          <p class="mt-1 text-sm text-neutral-500 dark:text-neutral-400">
            {{ clients().length }} client{{ clients().length !== 1 ? 's' : '' }}
          </p>
        </div>
        <button mat-flat-button color="primary" (click)="openCreate()">
          <mat-icon>add</mat-icon>
          New client
        </button>
      </div>

      @if (loading()) {
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          @for (i of [1, 2, 3]; track i) {
            <div class="h-32 animate-pulse rounded-xl bg-neutral-100 dark:bg-neutral-800"></div>
          }
        </div>
      } @else {
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          @for (client of clients(); track client.id) {
            <client-card [client]="client" />
          } @empty {
            <div class="col-span-3 py-16 text-center text-neutral-400">
              No clients yet. Create your first client to get started.
            </div>
          }
        </div>
      }
    </div>
  `,
})
export default class ClientList implements OnInit {
  private svc = inject(ClientService);
  private router = inject(Router);
  private dialog = inject(MatDialog);

  clients = signal<Client[]>([]);
  loading = signal(true);

  ngOnInit(): void {
    this.svc.list().subscribe({
      next: (clients) => {
        this.clients.set(clients);
        this.loading.set(false);
      },
      error: () => this.loading.set(false),
    });
  }

  openCreate(): void {
    const ref = this.dialog.open(ClientForm, { width: '480px' });
    ref.componentInstance.saved.subscribe((payload: Record<string, unknown>) => {
      this.svc.create(payload as Parameters<ClientService['create']>[0]).subscribe((client) => {
        this.clients.update((list) => [client, ...list]);
        ref.close();
        this.router.navigate(['/admin/clients', client.id]);
      });
    });
    ref.componentInstance.cancelled.subscribe(() => ref.close());
  }
}
```

- [ ] **Step 2: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/features/client-list.ts
git commit -m "feat: add ClientList route component"
```

---

## Task 16: ClientDetail feature

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/features/client-detail.ts`

- [ ] **Step 1: Create client-detail.ts**

```typescript
import {
  ChangeDetectionStrategy,
  Component,
  inject,
  input,
  OnInit,
  signal,
} from '@angular/core';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatTabsModule } from '@angular/material/tabs';
import { ClientService } from '../services/client.service';
import { MemoryTimeline } from '../components/memory-timeline/memory-timeline';
import type { Client } from '../models/client.model';
import type { Memory } from '../models/memory.model';

@Component({
  selector: 'client-detail',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterLink, MatButtonModule, MatIconModule, MatTabsModule, MemoryTimeline],
  template: `
    <div class="p-6">
      <!-- Back -->
      <a
        routerLink="/admin/clients"
        class="mb-6 inline-flex items-center gap-1 text-sm text-neutral-500 hover:text-neutral-800 dark:hover:text-neutral-200"
      >
        <mat-icon class="!h-4 !w-4 !text-base">arrow_back</mat-icon>
        All clients
      </a>

      @if (loading()) {
        <div class="h-10 w-48 animate-pulse rounded bg-neutral-100 dark:bg-neutral-800"></div>
      } @else if (client()) {
        <!-- Header -->
        <div class="mb-6 flex items-start justify-between gap-4">
          <div>
            <h1 class="text-2xl font-bold">{{ client()!.name }}</h1>
            <p class="mt-1 text-sm text-neutral-500 dark:text-neutral-400">
              {{ client()!.industry ?? 'No industry' }}
              @if (client()!.accountManager) {
                · {{ client()!.accountManager }}
              }
            </p>
          </div>
          <span
            class="rounded-full border px-3 py-1 text-sm font-semibold"
            [class]="statusClass()"
          >
            {{ client()!.status }}
          </span>
        </div>

        <!-- Tabs -->
        <mat-tab-group>
          <mat-tab label="Memory">
            <div class="pt-6">
              <memory-timeline [memories]="memories()" />
            </div>
          </mat-tab>
          <mat-tab label="Integrations">
            <div class="pt-6">
              <p class="text-sm text-neutral-500 dark:text-neutral-400">
                Integration configuration coming in the next build.
              </p>
            </div>
          </mat-tab>
        </mat-tab-group>
      } @else {
        <p class="text-neutral-400">Client not found.</p>
      }
    </div>
  `,
})
export default class ClientDetail implements OnInit {
  id = input.required<string>();

  private svc = inject(ClientService);

  client = signal<Client | null>(null);
  memories = signal<Memory[]>([]);
  loading = signal(true);

  ngOnInit(): void {
    this.svc.get(this.id()).subscribe({
      next: (client) => {
        this.client.set(client);
        this.loading.set(false);
        this.svc.listMemories(client.id).subscribe((mems) => this.memories.set(mems));
      },
      error: () => this.loading.set(false),
    });
  }

  statusClass(): string {
    const map: Record<string, string> = {
      'active': 'border-green-300 bg-green-50 text-green-700 dark:border-green-700 dark:bg-green-950 dark:text-green-400',
      'at-risk': 'border-amber-300 bg-amber-50 text-amber-700 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-400',
      'churned': 'border-red-300 bg-red-50 text-red-700 dark:border-red-700 dark:bg-red-950 dark:text-red-400',
    };
    return map[this.client()?.status ?? 'active'] ?? map['active'];
  }
}
```

- [ ] **Step 2: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/features/client-detail.ts
git commit -m "feat: add ClientDetail route component with memory timeline"
```

---

## Task 17: Routes and admin wiring

**Files:**
- Create: `AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/routes.ts`
- Modify: `AtlasOS_FE/atlas-web/src/app/domains/admin/routes.ts`

- [ ] **Step 1: Create clients/routes.ts**

```typescript
import { Routes } from '@angular/router';

const routes: Routes = [
  {
    path: '',
    loadComponent: () => import('./features/client-list'),
    data: { pageTitle: 'Clients' },
  },
  {
    path: ':id',
    loadComponent: () => import('./features/client-detail'),
    data: { pageTitle: 'Client' },
  },
];

export default routes;
```

- [ ] **Step 2: Add /clients to admin routes**

In `AtlasOS_FE/atlas-web/src/app/domains/admin/routes.ts`, add the clients route inside the `children` array after the `agents` route:

```typescript
{
  path: 'clients',
  loadChildren: () => import('./modules/clients/routes'),
  data: { pageTitle: 'Clients' },
},
```

- [ ] **Step 3: Build and verify**

```bash
cd AtlasOS_FE/atlas-web
npx ng build --configuration=development 2>&1 | tail -5
```

Expected: `Build at: ... - Hash: ... - Time: ...` with no errors.

- [ ] **Step 4: Run full backend test suite one final time**

```bash
cd AtlasOS_BE
pytest tests/ -v --tb=short
```

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add AtlasOS_FE/atlas-web/src/app/domains/admin/modules/clients/routes.ts
git add AtlasOS_FE/atlas-web/src/app/domains/admin/routes.ts
git commit -m "feat: wire clients module into admin routing"
```

---

## Self-Review

**Spec coverage check:**
- ✅ Firestore `clients` collection with profile + integrations — Tasks 3, 6
- ✅ `memories` subcollection — Tasks 3, 7
- ✅ Pinecone index with `text-embedding-3-small` — Tasks 4, 5
- ✅ Write path: Firestore → embed → Pinecone upsert — Task 7
- ✅ Read path: embed → Pinecone query (filtered by client_id) → Firestore batch fetch — Task 7
- ✅ `ClientRepo.assert_access` — Task 6
- ✅ FastAPI `/clients` CRUD routes protected by `get_current_user` — Task 8
- ✅ FastAPI `/memories` write, list, search routes — Task 9
- ✅ FE: Client models, service with snake_case mappers — Tasks 10, 11
- ✅ FE: Client list, detail, card, form, memory timeline — Tasks 12–16
- ✅ FE: Wired into `/admin/clients` routing — Task 17
- ✅ `action_log` collection — not in this plan (written by Capture Pipeline in Plan 2, not by this layer)

**Type consistency check:**
- `MemorySearchRequest` defined in `client_models.py` Task 3, used in `memories.py` Task 9 ✅
- `ClientRepo().assert_access` defined Task 6, used in routes Task 8 and 9 ✅
- `MemoryService().write` defined Task 7, used in route Task 9 ✅
- `mapClient` / `mapMemory` defined in `client.service.ts` Task 11, not referenced elsewhere ✅
- `ClientCard` imported in `client-list.ts` Task 15, defined Task 12 ✅
- `MemoryTimeline` imported in `client-detail.ts` Task 16, defined Task 14 ✅
- `ClientForm` used in `client-list.ts` Task 15 via `MatDialog`, defined Task 13 ✅

**Placeholder scan:** No TBDs, TODOs, or vague steps found.
