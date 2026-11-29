# ADR 0002 · Graph core: where the tree rules live

| | |
|---|---|
| **Status** | Accepted · 2026-10-04 |
| **Milestone** | M1 |

## Context
M1 adds graphs and a tree of topics: one parent per node, no cycles, re-parent by drag, and
two delete modes. These rules decide what context each topic inherits later (M3), so they must
hold no matter which client or code path changes the tree.

## Decisions

### 1. Rules are enforced in three layers, each catching what it can
| Layer | Guarantees |
|---|---|
| **Postgres** | Parent is in the same graph (composite FK `(graph_id, parent_id) → (graph_id, id)`); a node isn't its own parent (CHECK) |
| **`domain/tree.py`** | No cycles of any length; delete plans for `promote` and `cascade`. Pure functions, unit-tested without a DB |
| **Web UI** | Instant "can't move under its own descendant" message, before any request. Convenience only |

A cycle check can't be a table constraint, so the domain layer owns it. The database still
rejects anything the constraints can express, even if a future code path skips the service.

### 2. Structural changes lock the graph row
Re-parent and delete start with `SELECT … FROM graphs WHERE id = … FOR UPDATE`. Without this,
two concurrent moves, "A under B" and "B under A", could each pass the cycle check on their own
snapshot and together create a cycle (write skew). Locking one row per graph serialises
structural edits inside that graph and costs nothing at single-user scale. Renames and position
saves don't take the lock.

*Alternative considered:* `SERIALIZABLE` isolation with retry. More general but needs retry
logic in every write path; overkill here.

### 3. A thin `services/` layer between routers and the domain
ARCHITECTURE §2 has routers call the domain directly. In practice each use case needs
"load facts → ask the domain → write the result" in one transaction. That orchestration lives
in `services/`, so routers only translate HTTP and `domain/` stays free of I/O.

### 4. Recursive CTEs with the `CYCLE` clause
`ancestor_chain` and `descendants` use `WITH RECURSIVE … CYCLE id SET is_cycle USING path`
(Postgres 14+). If bad data ever contained a cycle, the query stops instead of looping forever.

### 5. Error contract: `{code, message}`
Tree-rule violations return **409** with a stable `code` (`cycle`, `cross_graph`, `self_parent`)
and a human-readable `message` the UI shows as-is. Missing entities return **404** with
`code: not_found`. Validation errors stay FastAPI's default 422.

### 6. Re-parent clears the saved position
Dropping a topic onto another sends `parent_id` with `pos_x/pos_y: null`, so the canvas places
it under its new parent. The UI applies this optimistically and rolls back if the server says no.

### 7. Tailwind now, shadcn/ui later
M1 needs only buttons, inputs and one dialog (native `<dialog>`). Tailwind v4 is in; shadcn/ui
is added when the chat and context-preview panels need tabs and richer components.

## Consequences
- Integration tests run against real Postgres (Testcontainers), so `make test` needs Docker.
- `owner_id` is checked on every query; replacing `get_current_user_id()` is the only change
  needed for multi-user auth later.
