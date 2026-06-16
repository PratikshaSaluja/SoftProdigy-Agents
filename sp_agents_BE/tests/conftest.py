import os
from unittest.mock import AsyncMock, patch

# Set dummy values before any agent module is imported.
os.environ.setdefault("ANTHROPIC_API_KEY", "test-api-key-not-real")
os.environ.setdefault("SEMRUSH_API_KEY", "test-semrush-key")
os.environ.setdefault("ASANA_ACCESS_TOKEN", "test-asana-token")
os.environ.setdefault("ASANA_PROJECT_GID", "test-project-gid")
os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")
os.environ.setdefault("LANGCHAIN_API_KEY", "test-langsmith-key")
os.environ.setdefault("LANGCHAIN_PROJECT", "sp-agents-test")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://sp_agents:sp_agents@127.0.0.1:5432/sp_agents_test")
os.environ.setdefault("KEYCLOAK_URL", "http://127.0.0.1:8080")
os.environ.setdefault("KEYCLOAK_REALM", "sp_agents")
os.environ.setdefault("KEYCLOAK_CLIENT_ID", "sp-agents-web")

os.environ.setdefault("PINECONE_API_KEY", "test-pinecone-key")
os.environ.setdefault("PINECONE_INDEX_NAME", "sp-agents-memories-test")
os.environ.setdefault("OPENAI_API_KEY", "test-openai-key")
os.environ.setdefault("LOOM_API_KEY", "test-loom-key")

patch(
    "api.dependencies.verify_access_token",
    new_callable=AsyncMock,
    return_value={"sub": "user-1", "email": "user@example.com"},
).start()
