# Mycelium — Architecture

| | |
|---|---|
| **Status** | Draft v1 · 2026-10-04 |
| **Related** | [../REQUIREMENTS.md](../REQUIREMENTS.md) · [../TECH_STACK.md](../TECH_STACK.md) |

Diagrams are Mermaid. They render on GitHub and in most Markdown viewers.

---

## 1. System overview

```mermaid
flowchart LR
    U([User]) --> WEB

    subgraph Browser
        WEB["React SPA<br/>React Flow canvas · Chat · Context preview · Summary"]
    end

    subgraph Backend["Backend (Python)"]
        API["FastAPI<br/>REST + SSE"]
        CB["Context Builder<br/>(core domain logic)"]
        WK["Procrastinate worker<br/>summary jobs"]
        LLM["LLM Gateway<br/>(LiteLLM)"]
    end

    subgraph Data
        PG[("PostgreSQL<br/>graphs · nodes · messages<br/>summaries · llm_calls · jobs")]
    end

    subgraph Providers["LLM providers"]
        GEM["Gemini (free tier)"]
        GRQ["Groq (fallback)"]
        OLL["Ollama (optional, local)"]
    end

    WEB -- "REST / SSE" --> API
    API --> CB
    CB --> PG
    API --> PG
    API --> LLM
    WK --> PG
    WK --> LLM
    LLM --> GEM
    LLM --> GRQ
    LLM --> OLL
```

**Ownership rule:** the **Context Builder** is the only code that decides what the LLM sees. Both the chat endpoint and the context-preview endpoint call it, so what the preview shows is exactly what gets sent.

---

## 2. Backend components

```mermaid
flowchart TB
    subgraph api["api/ — HTTP layer"]
        R1[graphs router]
        R2[nodes router]
        R3[messages router · SSE]
        R4[context router · preview]
        R5[search router]
    end

    subgraph domain["domain/ — pure logic, no I/O"]
        CB[context_builder.py<br/>assemble bundle]
        BG[budget.py<br/>trim order]
        TR[tree.py<br/>re-parent, cycle check, delete modes]
        SM[summariser.py<br/>summary prompt and merge]
    end

    subgraph infra["infrastructure"]
        REPO[db/repositories<br/>SQLAlchemy + recursive CTEs]
        GW[llm/gateway.py<br/>LiteLLM wrapper, token counts]
        JOBS[jobs/summary_task.py<br/>Procrastinate]
    end

    R2 --> TR
    R3 --> CB
    R4 --> CB
    CB --> BG
    R3 --> GW
    R3 --> JOBS
    JOBS --> SM
    SM --> GW
    CB --> REPO
    TR --> REPO
    R1 --> REPO
    R5 --> REPO
```

`domain/` has no imports from FastAPI, SQLAlchemy or LiteLLM. Its functions receive plain data and return plain data, which makes the context rules trivial to unit-test and property-test.

---

## 3. Data model

```mermaid
erDiagram
    USERS ||--o{ GRAPHS : owns
    GRAPHS ||--o{ NODES : contains
    NODES ||--o{ NODES : "parent of"
    NODES ||--o{ MESSAGES : has
    NODES ||--o{ LLM_CALLS : logs
    NODES ||--o{ NODE_REFERENCES : "references (v2)"
    MESSAGES ||--o{ NODES : "seeds branch"

    USERS {
        uuid id PK
        text display_name
        timestamptz created_at
    }
    GRAPHS {
        uuid id PK
        uuid owner_id FK
        text title
        timestamptz created_at
        timestamptz updated_at
    }
    NODES {
        uuid id PK
        uuid graph_id FK
        uuid parent_id FK "null = root, same graph only"
        uuid seed_message_id FK "set when branched from a message"
        text title
        text description
        real pos_x
        real pos_y
        text summary
        text summary_source "auto | manual"
        int summary_version
        timestamptz summary_updated_at
        tsvector search_vector
        timestamptz created_at
        timestamptz updated_at
    }
    MESSAGES {
        uuid id PK
        uuid node_id FK
        text role "user | assistant | seed"
        text content
        int token_count
        tsvector search_vector
        timestamptz created_at
    }
    LLM_CALLS {
        uuid id PK
        uuid node_id FK
        text purpose "chat | summary"
        text provider
        text model
        jsonb context_bundle
        int prompt_tokens
        int completion_tokens
        int latency_ms
        text status
        timestamptz created_at
    }
    NODE_REFERENCES {
        uuid id PK
        uuid from_node_id FK
        uuid to_node_id FK "any graph"
        bool enabled
        timestamptz created_at
    }
```

**Invariants (enforced in `domain/tree.py` within one transaction):**
- `parent_id` must be in the same graph, and a node can't be its own ancestor (cycle check with a recursive CTE before re-parenting).
- `owner_id` is present from day one (single user for now), so multiple users later doesn't need a schema rewrite.
- `summary_source = manual` stops automatic summary updates until the user resets it.

**Ancestor chain (one query):**
```sql
WITH RECURSIVE chain AS (
  SELECT id, parent_id, title, summary, 0 AS depth
  FROM nodes WHERE id = :node_id
  UNION ALL
  SELECT n.id, n.parent_id, n.title, n.summary, c.depth + 1
  FROM nodes n JOIN chain c ON n.id = c.parent_id
)
SELECT * FROM chain WHERE depth > 0 ORDER BY depth DESC;   -- root → parent
```

---

## 4. Flow: one chat turn

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant W as React app
    participant A as FastAPI
    participant C as Context Builder
    participant DB as Postgres
    participant L as LiteLLM → provider
    participant Q as Procrastinate

    U->>W: Types message in node "Raft"
    W->>A: POST /nodes/{id}/messages (SSE)
    A->>DB: INSERT user message
    A->>C: build(node_id, new_message)
    C->>DB: ancestor chain (recursive CTE)
    C->>DB: node summary + recent messages
    C-->>A: context bundle (parts, tokens, trimmed flags)
    A->>L: stream completion(bundle)
    loop tokens
        L-->>A: token
        A-->>W: SSE data: token
    end
    A->>DB: INSERT assistant message + llm_calls row
    A->>Q: enqueue summarise(node_id) (same transaction)
    A-->>W: SSE event: done
    Q->>DB: load summary + latest turn
    Q->>L: summarise
    Q->>DB: UPDATE nodes.summary, summary_version+1
    Note over Q,DB: Skipped if summary_source = manual.<br/>Descendants pick up the new summary on their next turn (live inheritance).
```

---

## 5. Context bundle assembly

```mermaid
flowchart TB
    S[1 · System prompt 🔒] --> A
    A[2 · Ancestor summaries<br/>root → parent · parent 🔒] --> R
    R[3 · References — v2<br/>summaries only, not inherited] --> O
    O[4 · This node's summary] --> M
    M[5 · Recent messages<br/>verbatim] --> N
    N[6 · New user message 🔒] --> B{Over budget?}
    B -- no --> SEND[Send to LLM]
    B -- yes --> T[Trim in order:<br/>older messages → references → most distant ancestors]
    T --> SEND
```
🔒 = never trimmed. Siblings and cousins are never candidates for inclusion.

**Properties tested with Hypothesis (property-based tests):**
1. For any random tree and selected node, every part of the bundle comes from the node itself, one of its ancestors, or (v2) one of its references.
2. Total tokens ≤ budget, or else only locked parts remain.
3. Locked parts are never trimmed.

---

## 6. API surface (MVP)

| Method | Path | Purpose |
|---|---|---|
| GET/POST | `/graphs` | List / create graphs |
| PATCH/DELETE | `/graphs/{id}` | Rename / delete |
| GET | `/graphs/{id}/nodes` | All nodes and edges for the canvas |
| POST | `/graphs/{id}/nodes` | Create root or child (`parent_id`, optional `seed_message_id`) |
| PATCH | `/nodes/{id}` | Rename, move position, **re-parent** (cycle-checked) |
| DELETE | `/nodes/{id}?children=promote\|cascade` | Delete with a choice of what happens to children |
| GET | `/nodes/{id}/messages` | Chat history |
| POST | `/nodes/{id}/messages` | Send a message, **SSE stream** in response |
| GET | `/nodes/{id}/context-preview?draft=` | Same Context Builder, dry run |
| PUT/DELETE | `/nodes/{id}/summary` | Manual edit / reset to auto |
| GET | `/search?q=&graph_id=` | Full-text search across topics and messages |

---

## 7. Phase 2: data platform layer

```mermaid
flowchart LR
    PG[("App Postgres<br/>messages · nodes · llm_calls")] -->|dlt incremental load| RAW[("DuckDB<br/>raw")]
    RAW --> DBT["dbt<br/>staging → marts"]
    DBT --> M1[topic_activity]
    DBT --> M2[learning_gaps]
    DBT --> M3[revisit_schedule]
    DBT --> M4[llm_cost_daily]
    M1 & M2 & M3 --> INS["Insights API<br/>(F3 in the app)"]
    M4 --> OPS[Cost / latency dashboard]
    DAG{{Dagster<br/>schedules · asset lineage · dbt tests}} -.orchestrates.-> RAW
    DAG -.-> DBT
    RAW -. optional .-> SF[(Snowflake)]
```

Covers: incremental ingestion, layered dbt models with tests, orchestration with lineage, and analytics on LLM cost and usage. The same models can run against Snowflake.

---

## 8. Repository layout

```
mycelium/
├── apps/
│   ├── api/                      # Python · FastAPI (uv project)
│   │   ├── src/mycelium/
│   │   │   ├── api/              # routers, SSE
│   │   │   ├── domain/           # context_builder, budget, tree, summariser (pure)
│   │   │   ├── db/               # models, session, repositories, sql/
│   │   │   ├── llm/              # LiteLLM gateway, token estimates
│   │   │   ├── jobs/             # Procrastinate app + tasks
│   │   │   └── settings.py
│   │   ├── migrations/           # Alembic
│   │   └── tests/                # unit · property · integration (Testcontainers)
│   └── web/                      # React · TS · Vite
│       └── src/{api,components,features,stores}/
├── data/                         # phase 2: dlt pipelines, dbt project, Dagster definitions
├── docs/
│   └── ARCHITECTURE.md
├── docker-compose.yml            # Postgres only
├── Makefile                      # make dev · make test · make types
├── REQUIREMENTS.md
└── TECH_STACK.md
```

---

## 9. How the architecture meets the non-functional requirements

| Requirement | How |
|---|---|
| Swappable LLM providers | LiteLLM gateway; models set in `.env`; chat and summary models configured separately |
| Runs on 8GB, free | Only Postgres in Docker; cloud free tiers; local model optional |
| Privacy | Local Postgres; API keys stay on the server; `llm_calls.provider` is shown in the UI |
| First token in ~2s | SSE streaming; context built from summaries, so prompts stay small |
| Summaries never block or lose a chat | Job enqueued in the same transaction as the message; Procrastinate retries |
| Ready for a product later | `owner_id` from day one; stateless API; Postgres is easy to host anywhere |
| Portfolio quality | Pure domain layer, property-based tests, generated API types, CI, these docs |

---

## 10. Open items for build time
- Pin exact free-tier model IDs and check their current rate limits.
- Write the summary prompt and run a small evaluation (does it keep key facts across ~10 turns?).
- How many recent messages to keep verbatim (start with the last 6, adjusted to fit the budget).
- Auth approach when moving beyond single-user (out of scope for v1).
