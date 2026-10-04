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

## Status

Requirements, tech stack and architecture finalised. Next: scaffolding.
Evolves from the `graph-llm` prototype (React Flow UI, FastAPI + Neo4j CRUD, Ollama agent).
