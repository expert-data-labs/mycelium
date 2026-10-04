# Mycelium API

FastAPI service. See the root README for `make dev`.

```bash
uv sync                                   # install deps into .venv
uv run uvicorn mycelium.main:app --reload # run on :8000
uv run alembic upgrade head               # apply migrations
uv run pytest                             # tests
uv run ruff check . && uv run mypy        # lint + types
```

Layout follows `docs/ARCHITECTURE.md` §8: `api/` (routers), `domain/` (pure logic, no I/O),
`db/` (models, session, repositories), `llm/`, `jobs/`.
