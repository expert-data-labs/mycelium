# ADR 0003 · Chat streaming: a turn is saved whole or not at all

| | |
|---|---|
| **Status** | Accepted · 2026-11-29 |
| **Milestone** | M2 |

## Context
`POST /nodes/{id}/messages` streams the reply over SSE. The stream can end four ways: the
reply finishes, the provider fails, the user presses **Stop**, or the browser goes away (tab
closed, network drop). We have to decide what is in the database afterwards.

## Decisions

### 1. Roll back: nothing from an unfinished turn is saved
A turn is the user message plus the assistant reply. Both rows are written **in one
transaction after the last token has been sent**. If the stream doesn't reach that point
(Stop, disconnect, provider error), neither row exists.

*Why not save the partial reply marked `incomplete`?* Half answers would flow into the node's
history, and from M3 into summaries and the context of every child topic. Keeping only whole
turns means the history is always something the model actually finished saying. The cost is
small: the UI puts the user's text back in the input box, so resending is one keypress.

*Consequence:* this differs from the sequence diagram in ARCHITECTURE §4, which inserts the user
message first. The diagram describes the happy path; this ADR is the rule.

### 2. "Saved only after the last send" is guaranteed by construction
The stream is an async generator. The save happens in code that runs *after* the final
`yield` of a token. A generator only resumes past a `yield` once the server has handed that
chunk to the client, so a client that has gone away can never trigger the save. No polling of
`request.is_disconnected()` is needed.

The provider stream is wrapped in `contextlib.aclosing`, so when our generator is closed the
upstream LLM request is closed too and stops consuming tokens.

Edge case, accepted: if the client disconnects *after* receiving every token but before the
`done` event, the turn is saved. The user saw the whole reply, so that is the right outcome.

### 3. The stream's database work uses its own session
The request's session is only used to check the node exists and to load history, then it is
closed before streaming starts. The save opens a fresh session. A long reply therefore never
holds a pooled connection, and the outcome doesn't depend on when FastAPI tears down
dependencies relative to a streaming response.

### 4. `llm_calls` logs finished and failed calls, not cancelled ones
- **Finished:** `status = ok`, with tokens, total latency and time to first token.
- **Provider error:** `status = error`, with `error_code`. This is in the normal flow, so it is
  reliable, and M7's cost and reliability analytics need it.
- **Stop / disconnect:** not logged. Writing from a generator that is being torn down is
  unreliable. Abandoned streams do use tokens; if M7 needs that number, revisit then.

### 5. Fallback model only before the first token
The gateway tries `CHAT_MODEL`, then `CHAT_FALLBACK_MODEL`, but only if the first one fails
before producing any text. Switching models mid-reply would stitch two answers together. The
`start` event tells the UI which model is actually answering (the privacy requirement).

### 6. SSE wire format: JSON objects tagged with `type`
Each event is a single `data: {...}` line carrying `{"type": "start" | "token" | "done" |
"error", ...}`. The payloads are Pydantic models listed in OpenAPI, so the web app's types are
generated like everything else. `fetch` + `ReadableStream` reads them (POST needs a body,
which `EventSource` can't send).

Errors *before* streaming starts (unknown node, invalid body) are ordinary `404` / `422`
JSON responses. Once streaming has started the status is already `200`, so failures arrive as
an `error` event.

### 7. Messages are ordered by an identity column, not `created_at`
The user and assistant rows are inserted in the same transaction, so `now()` gives them the
same timestamp. `messages.seq` (a `bigint` identity) gives a strict order.

## Consequences
- Integration tests replace the gateway with a scripted fake via FastAPI's
  `dependency_overrides`; no test calls a real provider.
- The rollback rule is tested directly: the turn generator is closed after its first token and
  the test checks that no rows were written.
