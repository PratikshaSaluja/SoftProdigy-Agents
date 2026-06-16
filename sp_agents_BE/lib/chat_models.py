"""Pydantic models for the chat domain."""
from datetime import datetime
from typing import Any

from pydantic import BaseModel, model_validator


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
    # Fallback when X-Google-Token is missing (e.g. client token only in body, or proxies strip custom headers).
    google_access_token: str | None = None
    # Fallback for X-Microsoft-Token.
    microsoft_access_token: str | None = None
    # Optional CRM context for the Client Agent (memory search + updates default to this client).
    selected_client_id: str | None = None


class UpdateTitleRequest(BaseModel):
    title: str


class UpdateAgentRequest(BaseModel):
    """Partial update for `agents/{id}` — enable flag and/or LLM config."""

    enabled: bool | None = None
    chat_model_provider: str | None = None
    model_name: str | None = None

    @model_validator(mode="after")
    def at_least_one_field(self) -> "UpdateAgentRequest":
        if self.enabled is None and self.chat_model_provider is None and self.model_name is None:
            raise ValueError("At least one of enabled, chat_model_provider, or model_name is required")
        return self
