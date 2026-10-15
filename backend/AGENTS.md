# Backend contributor rules

Follow [ARCHITECTURE.md](ARCHITECTURE.md). These boundaries are implemented and
enforced by architecture tests; do not reintroduce the old mixed structure.
[BACKEND_REVIEW.md](BACKEND_REVIEW.md) is the historical review and resolution log.

- Keep routes focused on transport validation, typed dependency injection,
  calling a use case, response mapping, and translating named errors.
- Put public HTTP/WebSocket DTOs in `app/schemas/`, SQLAlchemy mappings in
  `app/models/`, and schema changes in Alembic migrations.
- Domain means shared English-learning concepts and rules. It must not import
  FastAPI, SQLAlchemy, providers, application configuration, I/O or task handling.
  Pydantic domain validation is allowed.
- Services coordinate application workflows and feature-specific helpers.
  Put SQL in repositories, provider interfaces/events and internal records in
  contracts, concrete adapters/file readers in lib, and shared-resource wiring
  in bootstrap. Keep capture/transcription lifecycle in the capture service.
- Services take typed internal arguments/results, not HTTP schemas or request
  objects. Share authoritative product rules across API, seed and generated data.
- Use one pattern per responsibility. Do not add empty forwarding layers or
  generic `helpers.py`/`utils.py` dumping grounds.
- Default to short repository transactions. Explicit shared HTTP transactions
  are allowed when multiple writes must be atomic. Never share a live session
  across concurrent tasks or hold a transaction during provider calls/playback.
- Preserve message ordering, persistence-before-history updates, monotonic
  active time, and commit-before-success/acknowledgement behavior.
- Make client/task ownership explicit. Evaluations may survive socket disconnect
  but must stop before application dependencies close. Preserve the single
  ordered socket writer and bounded cancellation behavior.
- Map expected database/provider failures to safe named errors and transport
  responses. Keep content logging opt-in. Do not expose arbitrary SDK exceptions.
- Preserve public API/protocol/PATCH behavior during structural work. Changes to
  validation strictness or transaction semantics require focused regressions.
- Update canonical imports, scripts, tests and docs together. Do not add internal
  compatibility aliases, global fallbacks, or silently optional production wiring.
- Remove obsolete implementations and unused configuration with their callers
  and tests. Retire stored-data formats through a tested Alembic migration before
  removing runtime compatibility readers; do not silently lose stored content.
- Run Ruff lint, Ruff format checks, and pytest using the commands in the
  architecture guide. Run applicable opted-in PostgreSQL checks against the
  intended migrated test database when persistence is affected. Report any skips
  or unavailable checks. Use fake providers for routine tests.
