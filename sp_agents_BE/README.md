# SP Agents — Backend

FastAPI API for SP Agents.

## One-command stack (recommended)

From the **SP Agents repo root**:

```bash
cp sp_agents_BE/.env.example sp_agents_BE/.env   # optional: add API keys for agents
docker compose up --build
```

Then open http://localhost:3873 and sign in via Keycloak.

**Test user:** `hughes.brian@company.com` / `Secure-Password-123$%^`

| Service | URL |
|---------|-----|
| Frontend | http://localhost:3873 |
| API | http://localhost:8000 |
| API docs | http://localhost:8000/docs |
| Keycloak admin | http://localhost:8080 (admin / admin) |
| Postgres (host) | `localhost:5433` (user `sp_agents`, password `sp_agents`, db `sp_agents`) |

First `docker compose up --build` takes several minutes (Angular production build). The API container runs `init_db.py` automatically on startup.

## Local development (without Docker for API/FE)

```bash
docker compose up -d db keycloak   # from repo root
cd sp_agents_BE
source .venv/bin/activate && pip install -r requirements.txt
cp .env.example .env
# Use port 5433 for host Postgres:
# DATABASE_URL=postgresql+asyncpg://sp_agents:sp_agents@127.0.0.1:5433/sp_agents
python scripts/init_db.py
uvicorn api.main:app --reload --port 8000
```

Frontend: `cd sp_agents_FE/sp-agents-web && npm start` → http://127.0.0.1:3873

## Environment variables

| Variable | Docker compose | Local dev |
|----------|----------------|-----------|
| `DATABASE_URL` | Set by compose (`@db:5432`) | `...@127.0.0.1:5433/sp_agents` |
| `KEYCLOAK_URL` | `http://localhost:8080` (browser) | Same |
| `KEYCLOAK_INTERNAL_URL` | `http://keycloak:8080` (API container) | Not needed |
| `KEYCLOAK_REALM` | `sp_agents` | `sp_agents` |
| `KEYCLOAK_CLIENT_ID` | `sp-agents-web` | `sp-agents-web` |
