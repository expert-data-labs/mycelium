# ADR 0001 · Walking skeleton choices

| | |
|---|---|
| **Status** | Accepted · 2026-10-04 |
| **Milestone** | M0 |

## Context
M0 wires every layer together with as little code as possible. A few small choices made here
shape later milestones, so they are written down.

## Decisions

### 1. Async SQLAlchemy with the psycopg 3 driver
The app uses `create_async_engine("postgresql+psycopg://…")`. Alembic runs synchronously from
the **same URL**, because psycopg 3 supports both modes under one dialect name.
- *Why async:* M2 streams LLM replies over SSE and M4's Procrastinate worker is async; a sync
  engine would block the event loop or force thread pools.
- *Why psycopg 3 over asyncpg:* one driver for app, migrations and Procrastinate (which is
  built on psycopg 3).

### 2. `/health` returns 503 when the database is down, with the same body
`200 {"status":"ok","database":"connected"}` or `503 {"status":"degraded","database":"unreachable"}`.
- Load balancers and uptime checks get a correct status code.
- The web app parses both, so it can say *which* part is down instead of a generic error.
- The DB check is a `SELECT 1` with a 2-second timeout, injected as a FastAPI dependency so
  tests can replace it.

### 3. Vite dev proxy instead of CORS
The browser calls `/api/*`; Vite forwards to `localhost:8000` and strips the prefix. Same
origin in dev, so no CORS middleware yet. Production hosting will decide later whether the
API sits behind the same origin or needs CORS.

### 4. Generated API types are committed, and CI checks for drift
`make types` exports FastAPI's OpenAPI spec (sorted keys, so diffs are stable) to
`apps/api/openapi.json`, then runs `openapi-typescript` into `apps/web/src/api/types.ts`.
Both files are committed. CI regenerates them and fails on any diff, so a backend change
that breaks the frontend contract can't merge silently.

### 5. Lazy engine creation
The engine is built on first use (`lru_cache`), so importing the app (for the OpenAPI export
and unit tests) never needs a running database.

## Consequences
- Integration tests against real Postgres (Testcontainers) start in M1.
- `uv.lock` and `package-lock.json` must be committed; CI installs with `--locked` / `npm ci`.
