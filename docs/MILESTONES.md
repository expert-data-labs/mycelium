# Mycelium — Milestones

| | |
|---|---|
| **Status** | Plan v1 · 2026-10-04 |
| **Related** | [REQUIREMENTS](../REQUIREMENTS.md) · [TECH_STACK](../TECH_STACK.md) · [ARCHITECTURE](ARCHITECTURE.md) |

> **How to read this.** Each milestone gives you something that works end to end and that you can demo. Don't start the next one until the current one meets its *Definition of done*. Effort is in **focused days**; spread them over evenings however suits you.

---

## Map

```mermaid
flowchart LR
    M0[M0 · Skeleton] --> M1[M1 · Graph core]
    M1 --> M2[M2 · Chat in one node]
    M2 --> M3[M3 · Context inheritance ★]
    M3 --> M4[M4 · Auto summaries]
    M4 --> M5[M5 · Branch, search, polish]
    M5 --> M6[M6 · Use it daily, ship v1.0]
    M6 --> M7[M7 · Data platform layer]
    M6 --> M8[M8 · References and v2]
```

| # | Milestone | Requirements covered | Effort |
|---|---|---|---|
| M0 | Walking skeleton | Setup, CI | 2–3 days |
| M1 | Graph core (no AI) | G1–G2, N1–N6 | 4–6 days |
| M2 | Chat in one node | C1–C3 | 3–4 days |
| M3 | **Context inheritance** ★ | X1, X2, X5, X6 | 4–6 days |
| M4 | Automatic summaries | X3, X4 | 3–4 days |
| M5 | Branch, search, polish | C4, N7, NFRs | 3–5 days |
| M6 | Use it daily → **v1.0** | Success criteria §7 | 2 weeks of real use |
| M7 | Data platform layer | F3 + phase 2 | 5–8 days |
| M8 | References and v2 | R1–R5, L1–L2, F1–F2 | open-ended |

---

## Why this order (the senior engineer's reasoning)

1. **Get every layer talking to each other first (M0).** Most side projects stall on setup and integration, not features. Once the browser can reach the API and the API can reach the database, every later step adds a feature instead of fixing plumbing.
2. **Graph before AI (M1).** The tree rules (one parent, no cycles, delete modes) are the foundation everything else stands on. Get them right while nothing else can break.
3. **One plain chat before smart chat (M2).** Prove streaming and the LLM wiring in isolation. When something breaks in M3, you'll know it's the context logic, not the plumbing.
4. **Inheritance before automatic summaries (M3 → M4).** This is the key move. Build and test inheritance with **summaries you write by hand**. That proves the core idea with no LLM unpredictability in the way. Automatic summaries then plug in behind a contract that already works.
5. **Use it before calling it done (M6).** You'll learn more from two weeks of real system design prep in it than from any extra feature.

---

## Working agreement

- **One branch and one PR per milestone task.** Review your own PR as if it were a teammate's, and ask me to review the important ones (marked 🔍).
- **Conventional commits** (`feat:`, `fix:`, `test:`, `docs:`, `chore:`).
- **Tests come with the feature**, not after it. The domain layer must have tests before its PR is merged.
- **When you change a design decision**, add a short decision record (ADR) under `docs/adr/`, explaining what changed and why.
- **Demo at the end of every milestone.** Record a 30-second screen capture. These become your README GIFs and your interview material.

---

## M0 · Walking skeleton
**Goal:** `make dev` brings up Postgres, the API and the web app. The page shows "API: healthy · DB: connected".

**Tasks**
- [ ] Repo layout per ARCHITECTURE §8: `apps/api` (uv project), `apps/web` (Vite React TS)
- [ ] `docker-compose.yml` with Postgres 17 and a named volume; `.env.example`
- [ ] FastAPI app, `pydantic-settings` config, `GET /health` that checks the database
- [ ] SQLAlchemy engine/session plus Alembic initialised (an empty first migration)
- [ ] Web: one page calling `/health` through TanStack Query
- [ ] `make types`: export OpenAPI → `openapi-typescript` → `apps/web/src/api/types.ts`
- [ ] Ruff + mypy + pytest; ESLint + Prettier + tsc + Vitest
- [ ] GitHub Actions: lint, type-check and test both apps; **fail if the generated API types are out of date** 🔍

**Definition of done:** a fresh clone, then `make dev`, reaches a working page in under 5 minutes, and CI is green.

**You'll learn:** uv, FastAPI dependency injection, Alembic, generating types from OpenAPI.
**Pitfall:** don't build features in M0. Each piece of the skeleton should be as thin as it can be while still working.

---

## M1 · Graph core (no AI)
**Goal:** create graphs, build a tree of topics on the canvas, drag to re-parent, delete with options, and everything persists.

**Tasks**
- [ ] Migration: `users` (seed one user), `graphs`, `nodes` (with `owner_id` and `parent_id`)
- [ ] `domain/tree.py` (pure functions): `validate_reparent` (same graph, no cycles), `plan_delete(mode=promote|cascade)` 🔍
- [ ] Repository layer: ancestor and descendant **recursive CTEs** (ARCHITECTURE §3)
- [ ] Endpoints: graphs CRUD, nodes CRUD, `PATCH /nodes/{id}` for rename, position and re-parent
- [ ] Web: graph list sidebar, React Flow canvas, add a root topic or child, rename, delete dialog
- [ ] ELK auto-layout for nodes without a saved position; save positions when a drag ends (debounced)
- [ ] Re-parent by dropping one node onto another, with an optimistic update and rollback if the server rejects it

**Tests:** unit tests for `tree.py` (cycles, crossing graphs, both delete modes); integration tests for the CTEs against a real Postgres (Testcontainers).

**Definition of done:** you can build the "System Design" tree from the mockup, reload, and it's all still there. Dropping a node onto its own descendant is rejected with a clear message.

**You'll learn:** recursive CTEs, keeping domain logic separate from storage, optimistic UI updates.
**Pitfall:** checking for cycles only in the UI. **The backend is the source of truth.**

---

## M2 · Chat in one node
**Goal:** click a topic, chat with the LLM, watch the reply stream in, and the history is saved. No inheritance yet.

**Tasks**
- [ ] Migration: `messages`, `llm_calls`
- [ ] `llm/gateway.py`: a LiteLLM wrapper with `stream_chat()` and `complete()`, model names from config, fallback model, usage capture
- [ ] `POST /nodes/{id}/messages`: saves the user message, streams the reply over SSE, then saves the assistant message and an `llm_calls` row 🔍
- [ ] Web: chat panel; reads the SSE stream with `fetch` + `ReadableStream`; stop button; error state
- [ ] Show the provider and model on each assistant message (the privacy requirement)

**Definition of done:** first token in about 2 seconds on Gemini Flash; closing the browser tab mid-stream doesn't leave half-saved data behind.

**You'll learn:** SSE, async generators in FastAPI, handling client disconnects, the LiteLLM provider abstraction.
**Pitfall:** saving the assistant message before the stream finishes. Decide what happens on disconnect (save the partial reply marked as `incomplete`, or roll back) and write that decision down.

---

## M3 · Context inheritance ★ *(the core of the product)*
**Goal:** each topic's AI receives its ancestors' summaries and nothing from other branches, and the Context preview shows exactly what is sent.

**Tasks**
- [ ] Add `summary` and `summary_source` to `nodes`. Summaries are **written by hand** in this milestone (a plain text area)
- [ ] `domain/context_builder.py`: `build(node, ancestors, own_summary, messages, draft, budget) -> Bundle` 🔍
- [ ] `domain/budget.py`: trim order per REQUIREMENTS §4.2; never trim locked parts
- [ ] Token estimation helper, with exact counts reconciled from `llm_calls`
- [ ] Chat endpoint uses the builder; store the full bundle in `llm_calls.context_bundle`
- [ ] `GET /nodes/{id}/context-preview?draft=` calls **the same builder** (a dry run)
- [ ] Web: Context preview tab with token bar, locked and trimmed markers, and the "never sent" list
- [ ] Canvas highlights the ancestor path of the selected topic

**Tests (the most important tests in the whole project):**
- Hypothesis **property tests** generating random trees: (1) the bundle never contains a node outside the selected topic's ancestor chain; (2) the total stays within budget unless only locked parts remain; (3) locked parts are never trimmed. 🔍
- Golden-file test: the exact bundle for the Raft example.

**Definition of done:** the demo from REQUIREMENTS §7.4 works. Re-parenting Raft under Messaging changes its preview immediately.

**You'll learn:** property-based testing, designing pure functions, prompt assembly.
**Interview angle:** "How do you guarantee isolation between branches?" Answer with the property tests.

---

## M4 · Automatic summaries
**Goal:** summaries maintain themselves after each turn; a manual edit pauses that; children pick up changes on their next turn.

**Tasks**
- [ ] Procrastinate setup plus a worker process in `make dev`
- [ ] Enqueue `summarise(node_id)` **in the same transaction** as saving the assistant message 🔍
- [ ] `domain/summariser.py`: prompt = previous summary + latest turn → new summary (capped length)
- [ ] Skip when `summary_source = manual`; `PUT/DELETE /nodes/{id}/summary` for editing and resetting
- [ ] Optimistic concurrency with `summary_version`, so two jobs can't overwrite each other
- [ ] Web: Summary tab with "auto-updated" or "edited by you" badge, reset button, and the list of topics that inherit it
- [ ] **A small evaluation:** 5 scripted conversations of about 10 turns each; check the final summary still contains the key facts. Keep the script in `apps/api/evals/`

**Definition of done:** chatting in Consensus changes what Raft's Context preview shows, with no page reload logic needed.

**You'll learn:** transactional job queues, idempotency, a lightweight way to evaluate LLM output.
**Pitfall:** summaries that drift or grow with every update. Cap the length and always summarise *from the previous summary plus the new turn*, never from the whole history.

---

## M5 · Branch, search, polish
**Goal:** the rest of the MVP plus the rough edges.

**Tasks**
- [ ] "Branch off" on any assistant message → child topic with `seed_message_id`; the seed shows in the new chat
- [ ] Full-text search: generated `tsvector` columns, a GIN index, `/search`; matches highlighted on the canvas
- [ ] Empty states, loading skeletons, error toasts, keyboard basics (Enter to send, Esc to close)
- [ ] Fallback to Groq when Gemini rate-limits; tell the user it happened
- [ ] Performance check: a graph with 200 topics should still pan smoothly
- [ ] Accessibility pass: labels, focus states, contrast

**Definition of done:** every requirement marked MVP in REQUIREMENTS.md is met. Tick them off in the PR description.

---

## M6 · Use it daily → v1.0
**Goal:** prove the tool is useful, then make it ready to show.

**Tasks**
- [ ] Use Mycelium for real system design prep for **2 weeks**. Keep a `docs/dogfood-log.md`: friction, bugs, wishes
- [ ] Fix the top 5 friction points
- [ ] README: GIF, quick start, architecture summary, "how isolation is guaranteed"
- [ ] A 2-minute demo video plus a written walkthrough
- [ ] Tag `v1.0.0`; write a short post-mortem of what you'd change
- [ ] Optional: give it to 5–10 people preparing for interviews. Do they come back without reminders? Do they branch?

**Definition of done:** you'd confidently share the repo link with a hiring manager.

---

## M7 · Data platform layer *(phase 2)*
**Goal:** learning insights (F3) and LLM cost analytics, powered by a real ELT stack (ARCHITECTURE §7).

**Tasks**
- [ ] `data/` project: **dlt** incremental load from Postgres → DuckDB
- [ ] **dbt**: staging → marts (`topic_activity`, `learning_gaps`, `revisit_schedule`, `llm_cost_daily`) with tests and docs
- [ ] **Dagster**: assets, daily schedule, lineage, and a data-freshness check
- [ ] Insights API plus an Insights view in the app
- [ ] Optional: point the same dbt project at Snowflake

**You'll learn / showcase:** incremental ingestion, dimensional modelling, orchestration, data quality checks. This is your data-platform story for interviews.

---

## M8 · References and v2
References R1–R5, AI-suggested subtopics, export to Markdown/PDF study notes, then the future enhancements (automatic branch suggestions, importing existing chats). Plan this properly after v1.0, using what you learned in M6.

---

## How each milestone runs with me as your reviewer
1. **Kick-off:** you tell me "starting M1". I give you a short brief: the design notes, the parts likely to cause trouble, and suggested first commits.
2. **Build:** you write the code and open PRs. Ask when you're stuck for more than about 30 minutes. That's not a weakness; it's how time gets spent well.
3. **Review:** I review 🔍 items like a senior reviewer would: correctness, tests, naming, edge cases.
4. **Demo and retro:** record the demo, then write down one thing that went well and one you'd change.
