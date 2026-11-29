# Mycelium 🍄

> Non-linear LLM conversations where context flows along the branches of a knowledge graph.

Linear chat threads lose context, or drag in everything. Mycelium treats every conversation as a **node** in a graph.
A new node inherits context **only from its ancestors** (the path you chose), not from unrelated branches.
Over time the graph becomes a visual map of your learning journey.

**For:** researchers, students, professors, and anyone who goes down rabbit holes.

## Core idea: hierarchical context

```
        [Distributed Systems]
          /             \
     [Kafka]          [Consensus]
      /     \               \
[Partitions] [Consumer Groups] [Raft]
```

Chatting in **Raft** sends the LLM: summaries of *Distributed Systems* → *Consensus* → *Raft*'s own history.
It does **not** send anything about *Kafka*.

## Stack

React + TypeScript + React Flow · Python + FastAPI · PostgreSQL · LiteLLM (Gemini / Groq / Ollama) · Procrastinate.
Phase 2 data layer: dlt → DuckDB → dbt → Dagster.

## Docs

- [REQUIREMENTS.md](REQUIREMENTS.md): purpose, features, decisions
- [TECH_STACK.md](TECH_STACK.md): stack and rationale
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): diagrams, data model, flows, API
- [docs/MILESTONES.md](docs/MILESTONES.md): build plan, M0 → v1.0 → data platform

## Quick start

Needs Docker, [uv](https://docs.astral.sh/uv/) and Node 22+.

```bash
make dev        # Postgres in Docker, migrations, API on :8000, web on :5173
```

Open http://localhost:5173. You should see **API: healthy · DB: connected**.

To chat, put a free API key in `.env`: `GEMINI_API_KEY` from
[Google AI Studio](https://aistudio.google.com), and optionally `GROQ_API_KEY` from
[Groq](https://console.groq.com) for the fallback model. Restart `make dev` after editing `.env`.

Other commands: `make test`, `make lint`, `make typecheck`, `make types` (regenerate the
frontend's API types from FastAPI's OpenAPI spec). `make help` lists everything.

## Status

M0 and M1 (graph core) done. M2 (chat in one topic, streamed over SSE) in progress.
Evolves from the `graph-llm` prototype (React Flow UI, FastAPI + Neo4j CRUD, Ollama agent).
