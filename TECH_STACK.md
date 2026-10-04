# Mycelium — Tech Stack

| | |
|---|---|
| **Status** | Decided · 2026-10-04 |
| **Related** | [REQUIREMENTS.md](REQUIREMENTS.md) · [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |

## Guiding principles

1. **Build towards a data engineering / data platform profile.** Python on the backend, SQL-first data modelling, and a real data layer in phase 2.
2. **Boring where it doesn't matter, deliberate where it does.** One database (Postgres) does storage, search, the job queue and later vectors.
3. **Runs free on an 8GB MacBook Air.** Only Postgres runs in Docker; cloud LLMs on free tiers; local models optional.
4. **Swappable LLM providers.** Changing provider or model is a config change, not a code change.

---

## Stack at a glance

| Layer | Choice | Role |
|---|---|---|
| **Front end** | React + TypeScript + Vite | Single-page app |
| Graph canvas | React Flow (`@xyflow/react`) | Topic graph: nodes, edges, drag to re-parent |
| Auto-layout | ELK (`elkjs`) | Tidy tree layout; users can still drag |
| Server state | TanStack Query | Fetching, caching, refetching after changes |
| UI state | Zustand | Selection, open panel, active tab |
| UI components | Tailwind CSS + shadcn/ui (Radix) | Accessible dialogs, tabs, inputs |
| API types | `openapi-typescript` | TS types generated from FastAPI's OpenAPI spec |
| **Backend** | Python 3.12+ + FastAPI | REST API + SSE streaming |
| Validation / settings | Pydantic v2, pydantic-settings | Request/response models, env config |
| Packaging | uv | Dependencies, virtualenv, scripts |
| **Database** | PostgreSQL 17+ | Graphs, nodes, messages, summaries, LLM call log |
| ORM / migrations | SQLAlchemy 2.0 + Alembic | Typed models; versioned schema changes |
| Tree queries | Recursive CTEs (raw SQL) | Ancestor chain, descendants, cycle check |
| Search | Postgres full-text search (`tsvector`) | Topic and chat search (N7) |
| Background jobs | Procrastinate (task queue inside Postgres) | Summary updates with retries; no Redis |
| **LLM layer** | LiteLLM | One interface for Gemini, Groq, Ollama; streaming |
| Default chat model | Gemini Flash (free tier) | Main chat; Groq as fallback |
| Summary model | Same as chat by default; optional local ~4B via Ollama | Background summaries |
| Token estimates | `tiktoken`-style estimate + safety margin | Context preview; exact counts logged after each call |
| **Testing** | pytest, Hypothesis, Testcontainers · Vitest · Playwright | Unit, property-based, integration, end-to-end |
| Code quality | Ruff, mypy · ESLint, Prettier, `tsc` | Lint, format, type-check |
| Logging | structlog (JSON) + `llm_calls` table | Debugging and LLM cost/latency tracking |
| **Local dev** | Docker Compose (Postgres only) + Makefile | `make dev` starts everything |
| CI | GitHub Actions | Lint, type-check, tests, API-type drift check |
| **Phase 2 data layer** | dlt → DuckDB (Snowflake optional) → dbt → Dagster | Learning insights (F3), LLM cost analytics |

---

## Key decisions

### D-T1 · PostgreSQL over Neo4j
- **The data is a shallow tree per graph, plus messages and summaries.** Fetching ancestors is one recursive CTE over a handful of rows.
- One store covers everything: relational data, full-text search, the job queue (Procrastinate) and, later, vectors (pgvector). Neo4j would still need a second store.
- Neo4j's JVM needs roughly 1–2GB of memory, a real cost on 8GB.
- SQL and Postgres are core data engineering skills; Cypher is niche.
- *Revisit if:* references (v2) grow into dense cross-graph links where queries traverse many hops, e.g. "everything connected to X within 4 hops".

### D-T2 · Python (FastAPI) backend over TypeScript (Node)
- Python is the standard language for data engineering and data platform roles, and the best-supported language for LLM tooling.
- FastAPI produces an OpenAPI spec automatically. The front end generates its types from it, which recovers most of the benefit of sharing types.
- *Trade-off accepted:* slower to build at first than in Node/TypeScript, and no shared validation code.

### D-T3 · LiteLLM as the LLM layer
- One `completion()` call for every provider (`gemini/…`, `groq/…`, `ollama/…`). Model names live in `.env`.
- Streaming, retries and fallbacks between providers are built in, and it reports token usage and cost.
- Chat and summaries use separate settings, so each can use a different model.

### D-T4 · Procrastinate (Postgres-based queue) over Celery/Redis or arq
- Summary jobs need retries and must never block a chat, but the volume is tiny.
- Jobs live in the same database, so a job is enqueued in the same transaction as the message it belongs to. That means no lost jobs and no extra infrastructure.

### D-T5 · SSE for streaming
- Server-sent events (one direction, over plain HTTP) are enough for streaming tokens. WebSockets would add complexity with no benefit.
- The front end reads the stream with `fetch` + `ReadableStream`, because sending a message needs a POST and `EventSource` only supports GET.

### D-T6 · ELK for automatic layout
- New nodes and branches get a sensible position automatically. A position the user drags to is saved and respected.

### D-T7 · Phase 2 data layer: dlt + DuckDB + dbt + Dagster
- It powers a product feature (F3, learning insights) instead of being a separate demo.
- Runs locally at no cost on DuckDB; the same dbt models can target Snowflake.

---

## LLM configuration (example `.env`)

```env
CHAT_MODEL=gemini/<flash-model-id>        # free tier
CHAT_FALLBACK_MODEL=groq/<model-id>
SUMMARY_MODEL=gemini/<flash-model-id>     # or ollama/<4b-model> on demand
CONTEXT_BUDGET_TOKENS=4000
GEMINI_API_KEY=...
GROQ_API_KEY=...
OLLAMA_BASE_URL=http://localhost:11434
```

Exact model IDs are pinned when the project is scaffolded, because free-tier model names change often.

---

## Hardware budget (8GB MacBook Air)

| Process | Approx. memory |
|---|---|
| Postgres (Docker) | ~150–300 MB |
| FastAPI + Procrastinate worker | ~150–250 MB |
| Vite dev server | ~200–400 MB |
| Browser tab | ~300–600 MB |
| *Optional* Ollama + ~4B model | ~3 GB, so only turn it on when you need it |

---

## Considered and rejected

| Option | Why not (for now) |
|---|---|
| Neo4j | See D-T1. Revisit for v2 if references become dense |
| Node/TypeScript backend | Faster to build, but doesn't build towards a data engineering profile (D-T2) |
| Go backend | Thinner LLM ecosystem; a candidate for a later separate service, e.g. the chat import pipeline (F2) |
| Redis + Celery | Extra infrastructure for very little job volume (D-T4) |
| LangChain | Too heavy for what Mycelium does. The context builder is our own core logic and should be explicit and tested |
| SQLite | Fine for single-user, but no Procrastinate, no pgvector, and weaker as a product foundation |
| Local-only LLM | 8GB of RAM limits it to ~4B models: weak chat quality |
