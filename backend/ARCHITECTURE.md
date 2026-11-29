# Backend architecture

These are the implemented backend boundaries. Follow them for new work and
refactors. [AGENTS.md](AGENTS.md) contains the contributor checklist.

## Responsibilities

| Location | Responsibility | Do not put here |
| --- | --- | --- |
| `api/` | HTTP/WebSocket entry points, dependency injection, request/response mapping, transport errors | SQL, provider SDK calls, product normalization |
| `schemas/` | Public HTTP and JSON WebSocket contracts, aliases, pagination, wire-value validation | ORM mappings, provider implementations, task handles |
| `domain/` | English-learning concepts, values, shared validation and pure rules | I/O, tasks, runtime configuration, HTTP details, prompt assembly |
| `contracts/` | Internal records, provider interfaces/events, collaborator protocols, safe boundary errors | Concrete implementations or application globals |
| `services/` | Workflows, coordination, cache publication, runtime state, feature-specific helpers | SQL, provider SDK calls, HTTP request objects/schemas |
| `repositories/` | PostgreSQL queries, locking, ORM mapping and short transactions | HTTP responses, prompt assembly, provider calls |
| `lib/` | Provider adapters, engine/factory, ORM metadata, file readers, logging, audio/codecs and task ownership mechanisms | Teaching policy and workflow decisions |
| `controllers/` | Stateful WebSocket commands, negotiation, event-to-wire mapping, connection lifecycle | Capture/transcription implementation, SQL, provider SDK calls |
| `bootstrap.py` | Concrete factories, shared clients/services/repositories, startup and shutdown | Feature validation or transport handlers |
| `main.py` | FastAPI construction, middleware, router registration, database health diagnostic | Shared-client implementation and feature workflows |
| `scripts/` | CLI/process/install/download/seed entry points | HTTP handlers or duplicated product rules |
| `alembic/` | Reviewed schema migrations | Runtime application queries |
| `prompts/`, `seeds/` | Prompt text and seed assets | Python implementation or credentials |

## What domain means

The domain is the product knowledge that remains meaningful without FastAPI,
PostgreSQL, OpenRouter or Kokoro: vocabulary entries, synonym rules, learner
preferences, valid teaching cards, valid active practice time, performance
assessments, personal memory keys and recurring mistake patterns.

For a vocabulary item:

- `domain/vocabulary.py` defines the shared entry and product rules.
- `schemas/vocabulary.py` defines public requests/responses and list filters.
- `models/vocabulary.py` defines stored columns, indexes and constraints.

Pydantic models are allowed in the domain when they provide shared product
validation. A domain model is not automatically an HTTP schema. Keep a single
source for rules shared by API input, seed data, generated suggestions and
stored-card recovery.

Response tasks, timers, capture counters and transcript assembly state belong
beside voice services. Provider event DTOs and cross-component interfaces belong
in contracts. Tutor prompt composition belongs in application services.

## Structure

```text
app/
  main.py
  bootstrap.py
  settings.py                       # environment configuration (never provider keys)
  api/
    dependencies.py                 # typed application-resource accessors
    voice.py
    vocabulary.py
    memory.py
    settings.py
    ai_settings.py                  # provider choices, API keys, model lists
    dashboard.py
    lessons.py                      # lessons, attempts, personal lessons, study plan
  schemas/
    voice.py
    voice_commands.py
    vocabulary.py
    memory.py
    settings.py
    dashboard.py
    pagination.py
  domain/                           # product concepts and shared rules (text.py: shared text rules)
  contracts/                        # internal values, interfaces and errors
  models/                           # SQLAlchemy mappings
  repositories/
    sessions.py
    settings.py
    ai_settings.py
    vocabulary.py
    memory.py                       # personal memories, mistake groups, memory vectors
    lessons.py                      # attempts, evidence, reviews, plans, generated lessons
    dashboard.py                    # read-only practice and vocabulary aggregates
  services/
    settings.py
    ai_settings.py
    dashboard.py                    # the whole dashboard in one read
    performance_evaluator.py
    transcript.py                   # conversation text as written into prompts
    meaning.py                      # shared base of the meaning-vector services
    performance_tracker.py
    memory_context.py               # core memory plus memories recalled by meaning
    memory_embeddings.py            # memory vectors: backfill and recall
    lessons/
      catalog.py                    # seeded library plus generated lessons
      context.py                    # lesson method, family, brief and state prompts
      runner.py                     # one attempt inside its voice session
      assessor.py                   # per-message lesson assessment
      generator.py                  # personal lessons written by the tutor model
      service.py                    # lesson and study-plan use cases
    vocabulary/
      service.py
      definer.py
      context.py
      embeddings.py                 # meaning vectors for items and search text
      suggestions.py                # live per-session vocabulary suggestions
    voice/
      capture.py                    # capture/transcription lifecycle
      input.py                      # offloaded batch transcription
      input_state.py
      turn.py                       # tutor reply/speech coordination
      state.py
      conversation.py               # bounded in-memory history/resume data
      synthesis.py                  # whole-text speech for previews and HTTP callers
      registry.py                   # app-owned sessions/evaluation tasks
      context.py                    # tutor instruction composition
      reply_stream.py
      text_segmenter.py
      tools.py
      visual_blocks.py
  controllers/
    voice_session.py
    voice_event_dispatcher.py
  lib/
    database.py                     # engine, session factory, get_db
    database_errors.py              # the errors that mean the database failed
    orm.py                          # Base/metadata without engine configuration
    logger.py
    timing.py
    audio.py
    protocol.py
    socket_writer.py
    tasks.py
    prompts.py                      # file loading only
    seed_files.py
    secret_store.py                 # API keys in an owner-only local file
    provider_urls.py                # the only addresses keys are sent to
    provider_directory.py           # key checks and model lists
    llm/                            # router, Chat Completions and Anthropic adapters, answer checks
    stt/                            # local Parakeet and cloud transcription
    tts/                            # shared PCM streaming, Kokoro and cloud speech
```

Use one module for a cohesive feature and a feature package when it has several
related modules. Do not create empty packages, generic helper dumping grounds,
or forwarding service classes just to make every feature look identical.

## Dependency direction

```text
api / controllers -> services -> domain + contracts
                           -> repositories -> models + lib.database / lib.orm
                           -> lib adapters implementing contracts
schemas -> domain + contracts
lib adapters -> contracts
bootstrap -> concrete implementations and their consumers
```

- Domain imports only its own layer and general-purpose validation/standard
  libraries. It must not import application configuration or infrastructure.
- Contracts can import domain values and other contracts, never implementations.
- Services accept typed internal arguments/results, not FastAPI request objects
  or HTTP schema classes with frontend aliases.
- Repositories can apply shared domain rules within their transaction; this
  preserves invariants that depend on the currently locked record. They do not
  choose product workflows or import services/schemas.
- Adapters translate external protocols and SDK failures. They must not choose
  teaching prompts or import application workflows.
- Mechanical lib helpers such as logging and PCM conversion are allowed in
  services. The boundary is infrastructure implementation versus product policy.
- Use narrow structural `Protocol` interfaces where collaborators need a shared
  contract; do not add generic repository hierarchies or interfaces for every
  class. LLM/STT/TTS contracts are structural protocols; batch STT remains
  synchronous and is offloaded with `asyncio.to_thread`.
- The health endpoint may execute `SELECT 1` directly as a diagnostic exception.

`tests/test_architecture.py` checks layer imports, wildcard imports and cycles.
Ruff checks imports, syntax issues, unused definitions/imports and modernization;
its formatter defines the Python layout.

## One feature pattern

```text
request -> schema validation -> route -> service -> repository / provider adapter
                                        |
                                        +-> domain rules
result  <- response schema   <- route <- internal result
```

Routes translate names/errors. Services coordinate behavior. Repositories run
SQL. Adapters translate provider protocols. Domain values carry shared meaning.
A simple read can call a repository or adapter directly; introduce a service
when there is actual policy, normalization or coordination.

Concrete shared resources are constructed in bootstrap and injected through
`api/dependencies.py`. Missing wiring returns an explicit unavailable error.
Tests provide explicit fakes/overrides; production does not silently choose a
global registry or disable persistence. Per-connection controllers own their
session-specific workflow components and callbacks.

Helpers used by only one workflow belong beside it. For example, phrase
segmentation, visual-block parsing and tool-call assembly belong with voice
reply processing. File readers belong in lib. Public DTOs belong in schemas;
internal vocabulary drafts and persistence records have separate ownership.

## Transactions and resource lifetime

- Share the engine and session factory, never an active `AsyncSession` across
  concurrent tasks or on a shared service instance.
- Default to one short transaction per repository operation. An HTTP workflow
  requiring multiple atomic writes may use `Depends(get_db)` and pass the
  session through its coordinating service. Helpers in that transaction must
  not commit independently. Session injection alone does not create atomicity.
- Keep the transaction owner explicit. `.begin()` commits on successful exit
  and rolls back on failure; `get_db()` closes a session but does not commit.
- Never hold a transaction across STT/LLM/TTS, playback or a socket lifetime.
  Preserve parent-row locking, message sequence allocation, persistence-before-
  history updates, monotonic duration and commit-before-success acknowledgements.
- The application owns the warmed local transcription model, provider clients,
  the session registry, and evaluation
  tasks. A session owns capture/reply tasks and per-session speech adapters.
  Adapters must not close shared clients supplied by the application.
- Evaluations may outlive a disconnected socket. On application shutdown, close
  sessions and drain/cancel/join registered background work before closing
  clients and disposing the engine. `TaskSupervisor` bounds task shutdown and
  rejects new work once shutdown begins.
- Capture owns its transcription/finalization/keepalive tasks. Cancel and join
  them during cleanup; never cancel a finalization task from inside itself.
- `SocketWriter` is the sole outbound frame writer. Preserve ordering,
  backpressure, cancellation and terminal-event behavior.
- Use Alembic for schema changes. Importing model metadata does not initialize
  the connection engine; migrations register models through `models/__init__`.
- Retire obsolete stored formats with a data migration before removing their
  readers. Run migrations before starting the updated backend. Correction cards
  use `data.items`; stop/reset require the bound timing identifiers and total.

## Validation, prompts and errors

- Keep product rules authoritative in domain. Keep HTTP aliases, PATCH omission
  versus clearing, and public response shapes in schemas.
- Default new write schemas to rejecting unknown fields. Existing vocabulary
  and voice permissiveness is preserved for compatibility; changing it requires
  deliberate client-contract review and regression coverage.
- Use typed internal records/changes for stable interfaces; raw JSON/provider
  payloads can remain dictionaries at their actual serialization boundaries.
- Workflows choose prompts and timeout policies. The voice workflow sends the
  tutor prompt first, then learner/vocabulary/card context and history. Provider
  adapters send the supplied messages without adding a hidden tutor prompt.
  Prompt files are reloaded for new requests.
- Translate SQL/provider failures into named errors at their implementation
  boundary, then map them to HTTP status codes/WebSocket events at transport.
  Expected HTTP speech outages/timeouts use safe structured errors; invalid
  audio and oversized uploads have explicit responses.
- Never forward arbitrary SDK exception strings to clients. Retain useful safe
  status/readiness errors constructed by an adapter. Log content only through
  `app_logger.content()` with `VOICE_LOG_CONTENT` enabled.

## Verification

From `backend/`:

```sh
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m ruff check .
.venv/bin/python -m ruff format --check .
.venv/bin/python -m pytest
RUN_POSTGRES_TESTS=1 .venv/bin/python -m pytest
```

Use fake providers for routine tests. Database tests build on
`tests/support/database.py`. Run PostgreSQL checks against the intended
migrated test database for repository/transaction/model/migration changes, and
report skipped or unavailable integration checks. Migration files
are excluded from automatic formatting and lint.

Update imports, tests, scripts, Alembic registration where needed and docs in
the same change as a move. Do not add compatibility shims for internal paths;
all repository callers use canonical imports.
