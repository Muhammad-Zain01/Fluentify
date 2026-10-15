# Backend structure and consistency review

Reviewed on 2026-10-15. Scope: all 68 Python modules under `app/` (6,453 lines),
the test suite, migration chain, scripts, and backend documentation. This is an
architecture review with targeted behavior checks, not a production load test
or a complete correctness/security audit.

This is the historical review of the pre-refactor backend. Paths and line
numbers in its findings refer to that baseline. The architecture cleanup has
now been implemented; current placement and rules are in
[ARCHITECTURE.md](ARCHITECTURE.md), with contributor guidance in
[AGENTS.md](AGENTS.md).

## Implementation resolution

- Extracted session/settings/vocabulary repositories and provider/internal
  contracts; updated application, CLI, migration registration and test imports.
- Centralized shared-resource construction/lifespan ownership in bootstrap and
  typed transport dependency access in `api/dependencies.py`.
- Moved public voice schemas to schemas, internal vocabulary drafts to domain,
  runtime voice state beside services, and prompt composition into workflows.
- Grouped voice/vocabulary application modules, extracted capture/transcription
  lifecycle, and moved evaluation scheduling/registry ownership out of controllers.
- Introduced an application-owned task supervisor and shutdown-order regression
  coverage. Added safe HTTP transcription/speech failure handling and upload
  limits, with endpoint regressions. Fixed finalization-timeout self-cancellation.
- Removed internal audio/protocol/observability shims and process-global registry
  fallbacks. Consolidated logging while preserving opt-in content logging.
- Added typed internal records, structural provider protocols, shared test fakes,
  Ruff configuration/dev requirements, and architecture import/cycle tests.
- Preserved existing permissive API schemas/PATCH behavior, transaction ordering,
  voice protocol, migrations, and process-local deployment scope. The cleanup
  does not add multi-worker coordination or change database schema.

The validation figures at the end of this document describe the original review
baseline, not the post-refactor suite.

## Post-refactor verification

- `RUN_POSTGRES_TESTS=1 .venv/bin/python -m pytest tests -q`: **205 passed**,
  **540 subtests passed**, **no skipped tests**, in 3.87 seconds. These include
  the local PostgreSQL transaction/migration checks with rollback-isolated
  fixtures and the new boundary/lifecycle/provider-failure regressions.
- Ruff 0.17.0 lint and format checks passed. `git diff --check` passed.
- `scripts/seed.py --dry-run` validated **712 vocabulary entries** without
  database writes.
- Provider behavior was tested with explicit fakes/mock transports; no live
  LLM/STT/TTS end-to-end session was exercised.
- One existing installed TestClient dependency deprecation warning remains.
  Runtime dependencies were not upgraded as part of the refactor.
- Historical migration files and frontend files were unchanged.

## Assessment

Keep the existing layered architecture and improve the boundaries. A framework
rewrite, a generic repository framework, or a wholesale feature-first redesign
would add migration cost without addressing the main confusion. The existing
models/schemas split is useful; provider adapters and the single socket writer
are useful boundaries worth preserving.

`services/` currently has 20 non-empty modules with at least five distinct jobs:
workflows, SQL storage, provider contracts, parsing/file helpers, and composition
wiring. `controllers/` also mixes transport orchestration, registry ownership,
and background evaluation. The concern is responsibility and dependency
direction, not simply the number of files.

Priorities below describe the cleanup order. Structural observations are design
debt, not claims that working code is broken.

## Behavior findings to fix first

### 1. Background evaluations have no application shutdown owner

Evidence: `app/controllers/performance_tracker.py:23-26,55-66` retains tasks in
module-global `_RUNNING`, deliberately allowing evaluation to outlive a socket.
`app/main.py:56-63` closes provider clients and disposes the engine without
draining or cancelling/awaiting those tasks.

Consequence: on shutdown/reload an evaluation can still be pending when its
dependencies close. A targeted mocked lifespan check started a real
`PerformanceTracker` evaluation with a blocking fake repository, exited the
lifespan, and observed the task still pending after `runtime.close()` had run.
This confirms missing ownership; it does not measure
how often an actual evaluation races shutdown.

Recommendation: make evaluation task tracking application-owned, give it a
bounded shutdown method, and run that before closing clients/database resources.
Preserve completion after ordinary socket disconnects. Add a lifespan regression
covering a task in flight, not only startup failure and engine disposal.

### 2. Known transcription failures escape the HTTP error contract

Evidence: `app/api/voice.py:82-97` delegates to transcription without mapping
`SttConnectionError`/`SttConfigError`, while the WebSocket path handles errors and
the settings and vocabulary routes map their named failures. The `/speak` route
at lines 100-111 maps two TTS errors but does not map synthesis timeouts.

Consequence: an expected provider failure can become an unstructured 500. A
targeted TestClient check with an injected transcriber raising
`SttConnectionError` returned `500 Internal Server Error`.

Recommendation: define consistent provider error translation for voice HTTP
operations, including timeouts, and return safe actionable responses. Add
endpoint regression tests for those failure modes. Do not turn every unexpected
programming exception into a successful response or silently suppress it.

## Structural findings

### 3. Database repositories are presented as services

Evidence: `services/session_persistence.py`, `services/settings_store.py`, and
`services/vocabulary.py` import SQLAlchemy/asyncpg and own queries and transaction
boundaries. `VocabularyStore` also applies product rules such as synonym removal
on rename (`services/vocabulary.py:178-192`), while request normalization lives
in `api/vocabulary.py:34-37`.

Consequence: a contributor cannot infer where SQL or product rules should go;
adding another feature can repeat either pattern. `ConversationStore` is an
in-memory history buffer with a persistence callback, so the suffix `Store`
currently means two different things.

Recommendation: extract durable queries into `repositories/`, name their classes
`SessionRepository`, `SettingsRepository`, and `VocabularyRepository`, and put
vocabulary normalization/update policy in its application service/domain rules.
Keep history buffering in voice services with a name that describes it. Keep the
existing short transactions; moving SQL does not require changing session scope.

### 4. Provider contracts and composition wiring share the services directory

Evidence: `services/llm.py`, `services/stt.py`, and `services/tts.py` define
interfaces/events, not workflows. LLM/STT use base classes raising
`NotImplementedError`; TTS uses `Protocol`. `services/dependencies.py` combines
provider availability checks, concrete adapter construction, a dependency bag,
and application resource lifecycle. Concrete adapters import these service
modules for their contracts.

Consequence: application policy and implementation wiring appear to depend on
each other, and the folder name does not identify which files are contracts.

Recommendation: put provider interfaces/events in `contracts/`; favor
`Protocol` for new structural interfaces. Move concrete factories and provider
lifecycle wiring to the composition root. Do not change synchronous batch STT
to async merely to make method signatures look alike.

### 5. Domain contains both product values and runtime/prompt concerns

Evidence: `domain/vocabulary.py`, `domain/performance.py`, and much of
`domain/learning_ui.py` are shared product validation. In contrast,
`domain/voice_turn.py:9,16-34` imports timing infrastructure and stores an
`asyncio.Task`, counters and transport progress. `domain/voice_input.py` includes
capture sequence/sample metadata. `domain/settings.py:33-46` assembles an LLM
system message. `domain/voice_events.py` defines cross-service delivery events
and a transport sink interface.

Consequence: domain presently means both product concepts and any internal DTO
or mutable state. That makes a simple placement definition impossible to follow.

Recommendation: retain shared product validation in domain; move response and
capture runtime state beside voice processing, application/provider contracts
to `contracts/`, and tutor prompt composition into voice services. Pydantic
domain models are appropriate and should not be moved merely because they
validate data. Split transport delimiters from card semantics only when useful;
preserve the single authoritative card validation model.

### 6. Public schemas and internal service interfaces are coupled inconsistently

Evidence: five HTTP DTOs are declared in `api/voice.py:27-54`;
`VocabularyDraft` is declared in `services/vocabulary_definer.py:21` and used
directly as an HTTP response model; `services/settings.py:9,54,72` imports and
accepts HTTP request models with frontend aliases. Other services accept plain
dicts/dataclasses. Settings rejects unknown input fields while vocabulary create
explicitly ignores them (`schemas/settings.py:20`, `schemas/vocabulary.py:23`).

Consequence: changing a public request representation can force service changes,
and callers outside HTTP must construct an HTTP-specific object. Client typos
also have different outcomes across write endpoints.

Recommendation: put HTTP DTOs in schemas, keep reusable vocabulary draft data in
an internal contract/domain type, map request models to typed internal arguments
at the route boundary, and standardize future write-schema policy. Preserve
existing PATCH null/omission behavior and review permissiveness changes with
clients instead of changing all validation during file moves.

### 7. VoiceSession remains the main concentration of responsibilities

Evidence: `controllers/voice_session.py` is 983 lines. It performs command
decoding, session negotiation, service construction, capture state, batch job
queuing, live-STT lifecycle/events, finalization, timing ownership, persistence
coordination, reconnect targeting, idle shutdown, and transport output.
`PerformanceTracker` has no FastAPI dependency but lives under controllers;
`SessionRegistry` mixes application ownership and concrete controller typing.

Consequence: capture/reset/disconnect changes require understanding a large
state machine; moving the file alone would not reduce that coupling.

Recommendation: keep the WebSocket command adapter/controller, move evaluation
scheduling to services, move registry ownership beside voice application state,
and extract capture/transcription lifecycle behind a cohesive component. Preserve
`VoiceTurnService`, which already isolates reply orchestration. Extract one
lifecycle at a time and use existing cancellation/reconnect tests as the guard.
Use a small structural session interface if moving the registry would otherwise
make services import concrete controllers.

### 8. Dependency lookup and lifetime policy have multiple entry points

Evidence: `_service`, `_store`, `_persistence`, and `_usage_service` each read
`app.state` in separate routers; vocabulary constructs its definer in a route.
Voice setup falls back to global `SESSIONS` and optional missing persistence
(`api/voice.py:121-131`); `VoiceSession` has the same registry fallback. Normal
startup correctly creates an app-owned registry, so the fallback is a secondary
path rather than the default production path.

Consequence: missing wiring can fail differently by feature, or silently change
voice persistence/registry behavior. Tests commonly bypass lifespan and set
state manually, so this alternative construction path is easy to retain.

Recommendation: consolidate typed dependency accessors in `api/dependencies.py`
and concrete construction in startup/bootstrap. Use explicit fakes/overrides in
tests and make intentionally storage-free scenarios explicit. Injecting services
with `Depends` does not require replacing per-operation DB sessions.

### 9. Prompt ownership differs between streamed and structured LLM requests

Evidence: `lib/llm/openrouter.py:16,20-22,41-55` reads and prepends the tutor
prompt itself. Structured completions receive `system_prompt` from their caller
at line 78. The prompt helper under `services/prompt.py` combines file loading
with teaching-card schema composition. The generic structured adapter also uses
`PERFORMANCE_TIMEOUT_SECONDS` for vocabulary definitions at line 89.

Consequence: replacing a streaming provider can change teaching behavior, and
tutor/evaluator/vocabulary prompt and timeout ownership follow different rules.

Recommendation: choose and compose prompts in their use-case services, read
files through a small loader in lib, and pass explicit messages/options to the
provider contract. Preserve current system-message order and per-request prompt
reload behavior. Pass timeout as a request option when separating evaluator and
vocabulary policies; keep the current defaults until deliberately changed.

### 10. Compatibility paths and test organization obscure the canonical structure

Evidence: `app/audio.py` and `app/protocol.py` re-export lib modules with wildcard
imports. `app/observability.py` wraps the shared logger; both styles are actively
used. These are compatibility paths, not duplicate audio/protocol implementations.
Tests import fixtures from sibling test modules and mix API, provider, domain and
PostgreSQL checks in the same feature files. Most runtime requirements are
unbounded and there is no backend pyproject/lint/type-check configuration.

Recommendation: migrate internal imports to canonical paths, consolidate logging
while retaining content gating, and remove shims only after checking callers.
Move shared fakes into test support as part of related moves. Add lightweight
formatter/linter/import-boundary checks once the boundaries are adopted; assess
dependency locking separately. Avoid making tooling setup a prerequisite for
every small cleanup.

## Existing strengths to preserve

- One engine/session factory; short database transactions and safe persistence
  failures; parent-session row locking for message sequence allocation.
- Message content/parts persisted together, and history updated after successful
  persistence. Monotonic active-time writes and commit-before-ack behavior.
- Provider-independent events and a single ordered `SocketWriter` for outbound
  frames; concrete provider adapters do not write directly to client sockets.
- Immutable learner settings snapshots published after commit; previews have
  independent adapters without closing shared application clients.
- Authoritative teaching-card validation reused across stream parsing, stored
  history and schema generation; parsing occurs before text reaches speech.
- Reviewed migrations, separate prompt/seed assets, explicit provider test fakes,
  and regression coverage for cancellation, interrupted replies and reconnects.

## Staged cleanup

1. **Behavior:** fix evaluation shutdown ownership and HTTP voice error mapping,
   each with focused regression coverage.
2. **Locations:** move inline HTTP schemas, provider contracts, SQL repositories,
   and concrete bootstrap wiring. Update imports, tests and docs together. Keep
   transaction and wire behavior unchanged in these moves.
3. **Boundaries:** introduce typed dependency accessors, decouple settings from
   HTTP DTOs, relocate runtime state, and make prompt ownership consistent.
4. **Cohesion:** group voice helpers, extract capture lifecycle, and relocate
   registry/evaluation scheduling. Move vocabulary rules into its service/domain
   boundary without adding empty forwarding layers to simple reads.
5. **Maintenance:** remove unused compatibility paths and add import/lint checks.

After stage 2 the placement confusion should already be substantially reduced.
Stage 4 carries the most behavioral risk and should be several small changes.

## Original review validation and limits

- `.venv/bin/python -m pytest tests -q`: **171 passed, 18 skipped**, with
  **371 subtests passed** in 3.08 seconds.
- The 18 skipped checks are opt-in PostgreSQL integration checks; no live
  database queries or migrations were validated in this review.
- One installed TestClient dependency deprecation warning was emitted. No
  dependency installation or upgrade was performed.
- Targeted mocked checks confirmed the transcription 500 and pending-task
  shutdown observations above; no live transcription/LLM/TTS request was needed
  for those reproductions.
- An AST import inventory found one apparent controller cycle involving
  `session_registry` and `voice_session`; the reverse import is under
  `TYPE_CHECKING`, so it is not reported as a runtime circular-import bug.
- The review does not establish multi-worker safety. Existing settings cache,
  reconnect tokens and timing ownership are intentionally process-local; a file
  reorganization does not change those documented deployment constraints.
