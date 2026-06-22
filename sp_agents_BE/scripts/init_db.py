#!/usr/bin/env python3
"""Create database tables and seed default agents.

Usage:
  cd sp_agents_BE && python scripts/init_db.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select

from lib.db import async_session_maker, engine
from lib.models import Agent, Base, CanvaOAuthState, OrchestratorAgent, UserCanvaToken, Workflow

_DEFAULT_LLM_CONFIG: dict[str, str] = {
    "chat_model_provider": "openai",
    "model_name": "gpt-4o-mini",
}

AGENTS: list[dict] = [
    {
        "id": "sheets",
        "name": "Google Sheets",
        "description": (
            "Search Drive, read spreadsheet data, and write updates using natural language."
        ),
        "enabled": True,
        "slug": "sheets",
        "icon": "table",
        "sort_order": 10,
        "config": dict(_DEFAULT_LLM_CONFIG),
    },
    {
        "id": "google_docs",
        "name": "Google Docs",
        "description": "Search Drive and read Google Docs using natural language.",
        "enabled": True,
        "slug": "google-docs",
        "icon": "file-text",
        "sort_order": 11,
        "config": dict(_DEFAULT_LLM_CONFIG),
    },
    {
        "id": "microsoft",
        "name": "Microsoft 365",
        "description": "Search OneDrive, read Word docs and Excel sheets via Graph API.",
        "enabled": True,
        "slug": "microsoft",
        "icon": "globe",
        "sort_order": 12,
        "config": dict(_DEFAULT_LLM_CONFIG),
    },
    {
        "id": "asana",
        "name": "Asana",
        "description": "List workspaces, projects, and tasks via the Asana API.",
        "enabled": True,
        "slug": "asana",
        "icon": "kanban",
        "sort_order": 20,
        "config": dict(_DEFAULT_LLM_CONFIG),
    },
    {
        "id": "semrush",
        "name": "Semrush",
        "description": "Live Semrush SEO/Trends/Projects data via MCP.",
        "enabled": True,
        "slug": "semrush",
        "icon": "search",
        "sort_order": 17,
        "config": dict(_DEFAULT_LLM_CONFIG),
    },
    {
        "id": "ghl",
        "name": "HighLevel",
        "description": "Go High Level / Lead Connector via MCP.",
        "enabled": True,
        "slug": "ghl",
        "icon": "globe",
        "sort_order": 18,
        "config": dict(_DEFAULT_LLM_CONFIG),
    },
    {
        "id": "canva",
        "name": "Canva",
        "description": "Create designs, autofill brand templates, and export assets via Canva Connect API.",
        "enabled": True,
        "slug": "canva",
        "icon": "palette",
        "sort_order": 19,
        "config": dict(_DEFAULT_LLM_CONFIG),
    },
    {
        "id": "client_agent",
        "name": "Client",
        "description": "RAG-based client CRM with semantic memory retrieval.",
        "enabled": True,
        "slug": "client",
        "icon": "users",
        "sort_order": 15,
        "config": {**_DEFAULT_LLM_CONFIG, "memory_rag_model": "gpt-4o-mini"},
    },
    {
        "id": "seo_brief",
        "name": "SEO Brief Agent",
        "description": "Generate structured SEO content briefs.",
        "enabled": False,
        "slug": "seo-brief",
        "icon": "file-text",
        "sort_order": 30,
        "config": dict(_DEFAULT_LLM_CONFIG),
    },
]


async def main() -> None:
    # Ensure all ORM models are imported before create_all.
    _ = OrchestratorAgent
    _ = Workflow
    _ = CanvaOAuthState
    _ = UserCanvaToken
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session_maker() as session:
        for row in AGENTS:
            existing = await session.get(Agent, row["id"])
            if existing:
                for key, value in row.items():
                    setattr(existing, key, value)
            else:
                session.add(Agent(**row))
        await session.commit()

    print("Database initialized and agents seeded.")


if __name__ == "__main__":
    asyncio.run(main())
