# SP Agents Web

Angular 21 admin UI for SP Agents.

## One-command stack (recommended)

From the **SP Agents repo root**:

```bash
docker compose up --build
```

Open http://localhost:3873 — sign in via Keycloak (`hughes.brian@company.com` / `Secure-Password-123$%^`).

## Local development

Requires API + Keycloak running (see [sp_agents_BE/README.md](../../sp_agents_BE/README.md)).

```bash
npm ci
npm start
```

Dev server: http://127.0.0.1:3873 — Keycloak config in `src/environments/environment.development.ts`.
