"""Pydantic models for client profiles and memories."""
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

MemorySourceKind = Literal["text", "google_sheet", "google_doc", "web_link"]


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
    slug: str  # kebab-case; becomes the Discord channel name
    industry: str | None = None
    account_manager: str | None = None
    contract_value: float | None = None
    integrations: ClientIntegrations = Field(default_factory=ClientIntegrations)
    discord_channel_id: str | None = None  # ignored: server sets from slug via Discord API when configured


class ClientUpdate(BaseModel):
    name: str | None = None
    slug: str | None = None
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
    discord_channel_id: str | None = None
    integrations: ClientIntegrations = Field(default_factory=ClientIntegrations)
    created_at: datetime | None = None


class MemoryWrite(BaseModel):
    """Index a memory: ``source_ref`` is exactly what the user entered (text note, Sheet/Doc id or URL, web URL).

    For ``google_sheet`` / ``google_doc``, the API route merges ``X-Google-Token`` (or this field) before
    calling ``MemoryService``. The token is **not** validated on this model because FastAPI parses the body
    before the route can read headers.
    """

    client_id: str
    source_kind: MemorySourceKind
    source_ref: str
    google_access_token: str | None = None
    type: Literal["context"] = "context"
    agent_id: str = "manual"
    tags: list[str] = Field(default_factory=list)
    source: Literal["discord", "chat", "agent_run", "manual"] = "manual"

    @model_validator(mode="after")
    def _validate_ref(self) -> Self:
        ref = (self.source_ref or "").strip()
        if not ref:
            raise ValueError("source_ref is required")
        sk = self.source_kind
        if sk == "web_link" and not ref.startswith(("http://", "https://")):
            raise ValueError("web_link source_ref must be an http(s) URL")
        return self


class MemorySearchRequest(BaseModel):
    """Search one client, or all clients you can access (Pinecone metadata filter)."""

    query: str
    top_k: int = 10
    client_id: str | None = None
    """Required unless ``all_accessible_clients`` is true."""

    all_accessible_clients: bool = False
    """If true, search across every client you are authorized for (up to server limits)."""

    @model_validator(mode="after")
    def _scope(self) -> Self:
        if not self.all_accessible_clients and not (self.client_id and str(self.client_id).strip()):
            raise ValueError("client_id is required unless all_accessible_clients is true")
        return self


class MemoryRagRequest(BaseModel):
    """RAG over client memories: retrieve with Pinecone, then grounded LLM answer."""

    query: str
    top_k: int = 8
    client_id: str | None = None
    all_accessible_clients: bool = False

    @model_validator(mode="after")
    def _scope(self) -> Self:
        if not self.all_accessible_clients and not (self.client_id and str(self.client_id).strip()):
            raise ValueError("client_id is required unless all_accessible_clients is true")
        return self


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
    source: Literal["discord", "chat", "agent_run", "manual"] = "manual"


class CaptureResponse(BaseModel):
    transcript: str  # the raw text that was processed
    summary: str
    memories_written: int
    proposed_actions: list[ProposedAction] = Field(default_factory=list)
