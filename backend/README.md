# Backend setup

Backend responsibility definitions and folder boundaries are documented
in [ARCHITECTURE.md](ARCHITECTURE.md). See [BACKEND_REVIEW.md](BACKEND_REVIEW.md)
for the original architecture review and implementation resolution, and [AGENTS.md](AGENTS.md)
for contributor rules.

To start the frontend and backend together, run `./start.sh` from the project
root after completing setup below. See the [project guide](../README.md).

## AI providers and API keys

Providers, models and API keys are chosen in the app under **Settings**, not in
`.env`. Nothing needs to be restarted after a change.

| Job | Providers |
| --- | --- |
| Language model (tutor and background checks) | OpenRouter (default), OpenAI, Anthropic |
| Speech to text | This computer (Parakeet, default), OpenAI, OpenRouter |
| Text to speech | This computer (Kokoro, default), OpenAI, OpenRouter |

- **Keys** are saved in `backend/.secrets/provider-keys.json`, readable only by
  your user account and ignored by Git. They are not stored in the database.
  The API returns only each key's last four characters, and a key is sent only
  to its own provider's fixed address. The backend has no sign-in: anyone who
  can reach it can use or replace the keys, so keep it on `127.0.0.1`.
- **Model choices** are stored in the `ai_settings` table
  (`alembic upgrade head` creates it). Each provider has default models, and
  you can pick another from its list or type a model ID.
- **Search by meaning** (word suggestions and memory recall) uses
  `openai/text-embedding-3-small` through an OpenAI or OpenRouter key.
  Anthropic has no embeddings, so with only an Anthropic key those two features
  are off. Both providers produce the same vectors, so switching keeps them.
- **OpenRouter voices:** replies play as raw PCM and OpenRouter does not report
  its sample rate, so only model families with a known rate are offered
  (`domain/ai_settings.py`).
- **OpenAI speech** models shut down on January 6, 2027, and OpenAI has named no
  replacement for the same endpoint. Settings warns about this.
- The dashboard's Credits card needs an OpenRouter key.

The cloud connections are tested against faked provider responses. Custom
OpenAI-compatible servers (for example Ollama) are not supported.

**Settings → Voice & speech** shows what each speech option needs, with copyable
setup commands and a **Check again** button. Listening and the tutor's voice are
chosen separately, so local and cloud speech can be mixed. The app does not
download local models itself; run the commands below.
`GET /api/settings/ai/local-setup` reports what is installed and whether a
Kokoro service (installed by the script, Docker or another way) is running.

The local speech models are optional. Without them the backend still starts,
and Settings can use cloud speech instead. Kokoro-FastAPI owns its PyTorch
model assets under `backend/.runtime/`; the backend does not download Kokoro
weights, and never switches to a paid provider by itself.

## Start Kokoro-FastAPI

For native macOS (including Apple Silicon), install `uv`, then run these
commands from `backend/` using the existing backend virtual environment:

```sh
brew install uv # only if uv is not already installed
.venv/bin/python scripts/kokoro_service.py setup
./start_backend.sh
```

Setup pins Kokoro-FastAPI to `v0.8.2`, installs its English language dependencies
in a separate virtual environment, and downloads its public model assets. The
installer limits Misaki's optional language extras to English; the upstream
API and model code stay intact. The checkout,
models, and caches live under the ignored `backend/.runtime/` directory.
Apple Silicon uses MPS; other machines use CPU. The female voice is `af_heart`.

The combined launcher at `backend/start_backend.sh` waits for the speech service
on port 8880 before starting the backend on port 8000. It reuses an already
available speech service and stops only processes it started when you press
Ctrl+C. Use `--port 8001` if you need a separate backend port. Setup is needed
once; use the launcher on later runs:

```sh
./start_backend.sh
```

From the project root, run `./backend/start_backend.sh` for the backend only,
or `./start.sh` to start both frontend and backend. From another directory,
use the absolute path to the appropriate script.
The first model warm-up can take longer than subsequent starts.

After updating the backend, run `.venv/bin/python -m alembic upgrade head` from
`backend/` before starting it. Revision `f9c5b8d3e021` converts stored single-fix
correction cards to the current `data.items` format, preserving message text and
part order. The runtime accepts only the current card format. Downgrading keeps
the normalized cards, which the preceding reader also supports.

To manage speech separately:

```sh
.venv/bin/python scripts/kokoro_service.py start
# In another terminal, from backend/:
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Starting the backend directly requires Kokoro to be running already.
`All connection attempts failed` at `/v1/audio/voices` means the configured
speech service is unreachable; starting the backend alone cannot load it.

### Docker alternative

Use the upstream CPU deployment on CPU-only machines or the documented GPU
deployment on supported hardware. Pin the upstream repository to release
`v0.8.2`, then follow its `docker/cpu` or `docker/gpu` Compose instructions:

```sh
git clone --branch v0.8.2 https://github.com/remsky/Kokoro-FastAPI.git
cd Kokoro-FastAPI/docker/cpu
docker compose up --build
```

The first upstream service start/build downloads the public Kokoro model and
voice files. Kokoro-FastAPI warms its configured default voice at service
startup; set `DEFAULT_VOICE=af_heart` in its Compose environment if that release
does not already use it. The English female voice `af_heart` is verified in the
upstream voice configuration. Keep the service local and expose port 8880 only
to loopback for this single-user development setup.

Verify `http://127.0.0.1:8880/v1/audio/voices` includes `af_heart`, then set
`KOKORO_BASE_URL=http://127.0.0.1:8880/v1` in `backend/.env` (see
`.env.example`). When the local voice is selected, backend startup checks the
service and voice. A failed check is logged and reported when speech is needed;
the app never switches to cloud speech by itself.

Kokoro-FastAPI returns mono signed 16-bit PCM at 24 kHz. The backend streams
phrase-sized requests in order and forwards PCM chunks while later LLM text is
still being generated. Its model stays warm in the long-running Kokoro service,
not in each websocket or phrase request.

## Speech-to-text

Recordings are transcribed locally by Parakeet TDT 0.6B v2 on Apple's MLX. It
runs on the Apple GPU at about 0.1 s per short clip, down from about 5.7 s with
the Whisper model it replaced. It is the default; Settings can choose OpenAI or
OpenRouter transcription instead. There is no live streaming transcription: the
browser records each utterance and sends it as one WAV recording.

MLX runs only on Apple Silicon Macs. `requirements.txt` installs `parakeet-mlx`
only there (an environment marker skips it on Linux and Intel Macs), so other
machines need a cloud transcription provider.

```sh
# From backend/, using the existing virtual environment:
.venv/bin/python -m pip install -r requirements.txt

# One-time model download (about 2.5 GB into models/parakeet). The backend
# never downloads models at runtime, and the download resumes if interrupted:
.venv/bin/python scripts/download_parakeet.py
```

When local transcription is selected, the backend loads the model at startup and
transcribes one short silent clip so the first real turn is not slow (otherwise
it loads on first use). `PARAKEET_MODEL` can point at a different local model
directory. If `parakeet-mlx` or the weights are missing, the app still starts;
the log names the fix and transcription fails until it is applied. Recordings must be 16-bit PCM WAV, which is what the browser
sends; Parakeet is an English-only model with no prompt option.

## PostgreSQL and migrations

Install the backend requirements and configure `DATABASE_URL` in the ignored
`backend/.env` file using the format documented in `.env.example`. The local
database is `english_learning_app`. Never put the real URL in `alembic.ini`.

PostgreSQL needs the [pgvector](https://github.com/pgvector/pgvector) extension
files (`brew install pgvector` for Homebrew PostgreSQL). The migration that adds
vocabulary vectors runs `CREATE EXTENSION IF NOT EXISTS vector`.

`app.lib.database` owns one async SQLAlchemy engine and session factory;
`app.lib.orm` owns model metadata independently of connection configuration.
HTTP endpoints can use `Depends(get_db)` for a session that closes after the
request; commit changes explicitly. WebSocket handlers should instead open a
`session_factory()` context for each database operation. The FastAPI lifespan
disposes the engine on shutdown, and `/health` checks PostgreSQL with `SELECT 1`
(returning 503 if it is unavailable).

Run these commands from `backend/`:

```sh
# Check the current migration revision without changing application schema:
.venv/bin/python -m alembic current

# After defining models and importing them in alembic/env.py:
.venv/bin/python -m alembic revision --autogenerate -m "Describe schema change"

# Review the generated migration before applying it:
.venv/bin/python -m alembic upgrade head
```

Alembic loads the same `DATABASE_URL` as the application. The initial migration
creates `sessions` and `messages`; schema changes use migrations rather than
`create_all()`.

Session and message models live in `app/models/session.py` and
`app/models/message.py`. Export future models in `app/models/__init__.py` so
Alembic discovers their metadata; existing imports from `app.models` remain
available. `POST /api/voice/sessions` creates a durable conversation before the
voice socket opens; `session.start` ensures or recovers its active database record. Typed and transcribed user messages and
tutor replies are committed before they enter the bounded LLM history; the
database retains all messages even when older LLM context is trimmed. Interrupted
replies save their partial text while the LLM history keeps its existing marker.
Each write uses a short transaction, and locking the parent session keeps message
sequence numbers unique under concurrent writers. Database failures are reported
without exposing SQL, message content, or credentials.

The existing one-time, in-memory reconnect token retains the database session ID
without duplicating prior messages. Resume tokens require a valid in-memory snapshot and are not restart-proof.
A client can also supply a durable database session ID to recover bounded
history from PostgreSQL; `GET /api/voice/sessions` lists saved conversations. Explicit reset/stop marks the previous session completed and preserves
its stored messages. Transport disconnects leave it active for reconnects.
`started_at` defaults to the creation timestamp. Explicit completion sets
`ended_at`; `duration_seconds` stores cumulative active practice time (see below).

Run PostgreSQL integration tests against the migrated local database with:

```sh
RUN_POSTGRES_TESTS=1 .venv/bin/python -m pytest tests/test_session_persistence.py -q
```

These tests roll back their fixtures; ordinary backend tests need no database
connection.

## Learner settings

Migration `e8a4c7b2d910` adds `learner_settings`, a singleton table for the current
single-learner application. Run `.venv/bin/python -m alembic upgrade head` before
starting the updated backend. Typed columns store the trimmed name (0–60
characters), daily goal (10, 15, 20, 30, 45 or 60 minutes), difficulty
(`beginner`, `intermediate`, `advanced`) and optional voice ID, plus creation and
update timestamps. A missing record defaults to an empty name, 30 minutes,
intermediate level and `KOKORO_VOICE`. The migration does not read browser storage.
Downgrade removes the settings table and its saved preferences.

The HTTP controller in `app/api/settings.py` uses schemas in
`app/schemas/settings.py`, the application-owned `SettingsService`, and the
short-transaction `SettingsRepository`. SQLAlchemy metadata is exported through
`app/models/__init__.py`. Environment/provider configuration remains in
`app/settings.py`; learner preferences live separately.

- `GET /api/settings` returns
  `{"fullName": "", "dailyGoal": 30, "difficulty": "intermediate", "voice": "af_heart"}`
  (the effective configured or saved voice).
- `PATCH /api/settings` accepts any non-empty subset of those four fields and
  returns all effective settings after commit. Omitted fields are preserved;
  unknown fields, explicit nulls, invalid types and unsupported values return
  422. Use `{"fullName": ""}` to clear the name. Voice updates additionally
  check current availability in Kokoro before writing.
- `GET /api/settings/voices` returns
  `{"voices": [{"id": "af_heart", "name": "Heart", "accent": "american"}, ...]}`.
  Only available non-legacy female American (`af_`) and British (`bf_`) English
  voices are offered; legacy `v0` variants and blends are excluded.
- `POST /api/settings/voice-preview` accepts `{"voice": "bf_emma", "text": "Hello!"}`.
  Trimmed text must contain 1–200 characters. It returns mono PCM16 `audio/wav`
  using an independent adapter and the configured default speed. Previewing
  never saves preferences, changes the active conversation, or closes shared
  provider clients. Cancelling a preview closes its adapter.

Settings load once at startup into an immutable in-memory snapshot. Updates are
serialized, publish to the cache only after a successful commit, and complete
commit/cache publication if the caller disconnects. Database failures return
503 and keep the previous snapshot. Startup fails explicitly if settings cannot
load or a saved voice is no longer available; restore that voice in Kokoro or
clear its database preference before restarting. The cache supports one backend
process; multiple workers need shared invalidation before deployment.

Each tutor reply reads one snapshot without a database query. The name and level
are added as learner context, alongside existing vocabulary and visual-card
instructions; name content is represented as JSON data. A voice change replaces
the retained adapter before the next reply, keeping one voice throughout a reply.
Existing session speech-speed preferences and automatic playback remain in
effect. The daily goal is stored and exposed for progress features; it does not
add daily aggregation or reminders. Microphone and session speech-speed choices
remain browser/session preferences.

The Settings page reads and autosaves name, daily goal and level through these
endpoints. The practice-time card uses the same saved daily goal for its target,
remaining minutes and progress bar. Frontend saves are serialized and confirmed
server values are shared across views; navigation and browser focus refresh them.
Failed loads/saves show an error and retry control rather than a fabricated goal.
The voice selector uses the same API record. No old browser values are silently
imported into the database; device/session audio preferences remain local.

Run settings checks from `backend/`:

```sh
.venv/bin/python -m pytest tests/test_settings.py -q
RUN_POSTGRES_TESTS=1 .venv/bin/python -m pytest tests/test_settings.py -q
```

The PostgreSQL checks create a random schema inside a rolled-back transaction;
they do not change the application's saved preferences.

## Events and transport ownership

- `LlmRouter` (`lib/llm/router.py`) sends each request to the provider chosen in
  Settings. `stream_chat()` yields typed text/completion events for the tutor;
  `complete_json()` returns one strict structured-output object. Background
  checks pass `HELPER_MODEL` to use the background model. `ChatCompletionsLlm`
  serves OpenRouter and OpenAI; `AnthropicLlm` uses the Messages API.
- Prompts live in `backend/prompts/` and are read per request by name:
  `tutor.md` (Mira's conversation) and `evaluator.md` (strict performance
  examiner). The two prompts are never combined.
- `TextSegmenter.feed()` and `.finish()` yield complete phrases from partial LLM
  deltas. `ReplyStreamService.stream_reply()` also flushes safe word boundaries
  on an independent deadline, even while waiting for the next LLM delta.
- `VoiceTurnService._run_response()` coordinates LLM and speech generation,
  completion, tool argument validation, and conversation history commits.
- `KokoroFastApiTts._run()` consumes queued phrase jobs;
  `_stream_phrase()` emits `TtsAudio` and `TtsFlushed` events to the service's
  TTS event loop. No provider adapter writes to a WebSocket.
- `VoiceSession.handle_text()` dispatches decoded client commands to
  `handle_event()`; `handle_binary()` dispatches version-1 audio frames.
- `VoiceTurnService._tts_events_loop()` consumes TTS provider events and
  `_on_audio()` assigns frame sequence/sample offsets. The service emits typed
  domain events through `VoiceEventDispatcher.dispatch()`, which maps them to
  the existing WebSocket protocol.
- `SocketWriter.send_control()` / `.send_audio()` enqueue outbound frames;
  `SocketWriter._run()` is the only function that calls
  `websocket.send_json()` or `websocket.send_bytes()`.
- `protocol.event()` creates a versioned control-event dictionary; it does not
  send it. The existing binary audio frame remains 38-byte-header version 1.

## Visual teaching cards

- The tutor may put up to two cards in a reply as `<json>{"type": ..., "data": {...}}</json>`
  blocks. `app/domain/learning_ui.py` is the only schema: six strict types
  (correction, alternative, vocabulary, grammar, pronunciation, practice), no
  extra keys, trimmed non-empty strings, 8 KiB per block. Its generated JSON
  Schema is injected into `prompts/visual_cards.md` at `{{CARD_SCHEMA}}`.
- Cards are prompted only when the client sends
  `capabilities: {"ui_cards": true}` in `session.start`; `session.ready`
  echoes `capabilities.ui_cards`.
- `VisualBlockParser` (`app/services/voice/visual_blocks.py`) runs inside
  `ReplyStreamService` before the segmenter, so block contents never reach chat
  text or TTS, whatever the chunking. Invalid, oversized or unfinished blocks
  are dropped and logged as `reply.card.dropped` (reason only, no content); a
  block without a closing tag silences the rest of the reply. A reply that is
  only a card fails like an empty reply.
- Correction cards are also spoken, without the LLM: right after the card,
  `card_speech` in `learning_ui.py` builds speech from the validated fields
  ("Instead of "…", say "…". Reason.", with First/Second… for several items)
  and feeds it through the segmenter. Raw JSON never reaches TTS, the spoken
  correction is not added to the chat text, and other card types stay silent.
- Wire events: `assistant.text.delta` carries `part_index`; `assistant.ui`
  carries `turn_id`, `part_index` and the validated `ui` card;
  `assistant.text.done` adds `parts` (ordered text and card parts) for replies
  with a card. Protocol version stays 1.
- `messages.parts` (JSONB, nullable, migration `d7b3e9a1c4f2`) stores those
  parts next to `content`, the combined spoken text, in the same transaction.
  Restored history returns `parts` after validating them again (invalid parts
  fall back to text). The LLM gets a short plain-text note for each card
  (`[Shown correction card — ...]`), never the JSON. Downgrading drops the column and
  loses stored cards, but keeps each message's text.

## Session performance

Every `PERFORMANCE_EVERY_LEARNER_MESSAGES` (default 5) learner messages,
`PerformanceTracker` starts a plain `asyncio` task. It assesses the learner
messages after the stored checkpoint (`evaluated_through`) in batches of that
size, with their tutor replies, plus earlier messages as labelled context up to
`PERFORMANCE_WINDOW` (default 10) messages per request. Batches run one at a
time and never cancel each other; if more full batches are waiting (for example
after a reconnect), they are assessed in turn, so no learner message is skipped
or assessed twice. `PerformanceEvaluator` scores the batch and saves the result
to `sessions.performance` as `{"current": snapshot, "previous": snapshot | null}`.
Score changes are derived by the client and never stored. The conversation
never waits for evaluation; failures keep the previous snapshot and checkpoint,
are logged as `performance.failed`, and retry on the next learner message.

- `session.ready` includes `performance` (omitted when none exists yet). A
  session that resumes with a full batch waiting starts its evaluation at once.
- After each saved evaluation the server sends
  `{"type": "performance.updated", "session_id", "performance": {"current", "previous"}}`.
- When an evaluation fails it sends `{"type": "performance.failed", "session_id"}`
  so the client can leave its scoring state.
- A snapshot contains `scores` (`grammar`, `vocabulary`, `fluency`: 0–100 or
  `null` when there is not enough evidence), `mistakes` (`category`, `said`,
  `better`, `why`; each quote is verified against the learner's own words),
  `summary`, `evaluated_through` (last message sequence number) and `created_at`.

## Session titles

Untitled conversations are named once, automatically. After
`SESSION_TITLE_AFTER_LEARNER_MESSAGES` (default 2) learner messages,
`AutoTitler` starts a background task that sends the latest
`SESSION_TITLE_MESSAGES` (default 30) messages to the model with
`prompts/session_title.md` and stores a short `title` and a one-line `summary`
(`sessions.summary`, migration `c8f2a6d4e913`). The save only fills a session
whose title is still empty, so it never overwrites a learner's own title, and a
session with a title is never named again automatically. A resumed untitled
session is named on connect. Failures are logged as `session_title.failed` and
retried on the next learner message; the conversation never waits for them.

- After an automatic title is saved the server sends
  `{"type": "session.titled", "session_id", "database_session_id", "title", "summary"}`.
- `GET /api/voice/sessions/{id}` returns one session summary (404 when missing).
  Session list and detail summaries include `lesson_id` for lesson and review
  conversations, or `null` for ordinary chats. Clients use it to reopen the
  lesson interface even when the conversation has been renamed.
- `PATCH /api/voice/sessions/{id}` with `{"title"}` renames it (at most 80
  characters; the summary is kept).
- `DELETE /api/voice/sessions/{id}` deletes a conversation with its messages and
  cached progress analyses (409 while it is open in a tab). Learner memory and
  vocabulary are kept.
- `POST /api/voice/sessions/{id}/title` writes a new title and summary from the
  current transcript (422 before the learner has said anything, 502 when the
  model fails).

## Learner memory

Long-term memory shared by all conversations, in two tables (migration
`a1d4f6c8e2b7`). Neither table references messages or sessions, so deleting a
conversation keeps what was learned.

- `personal_memories`: one row per fact, goal, preference or event, keyed by
  `memory_key` (`<area>.<slug>`, for example `work.profession`). The area
  decides `kind` and `category` (`app/domain/memory.py`). The same evaluator
  call that scores a batch returns memory candidates; each must be a valid key
  and quote a new learner message, and is saved in the same transaction as the
  snapshot. Repeating a fact refreshes `last_confirmed_at`; a changed value also
  sets `updated_at`. A manual edit (`PATCH`) sets `manually_edited`, and
  extraction then leaves that row unchanged.
- `mistake_patterns`: one row per recurring mistake group (closed list in
  `app/domain/mistakes.py`) with `occurrence_count`, first/last seen and the
  latest 5 `recent_examples`. Only correction cards count: each card item names
  a `pattern`, and when the tutor message is saved, every item that quotes the
  learner's last message adds 1 to its group (once per group per message) in
  the same transaction, inside a savepoint so a memory failure never loses the
  message. The five-message evaluation does not add to these counts.
- `MemoryContext` gives the tutor one system message with active memories
  (past events excluded) and the 3 most frequent mistake groups seen in the last
  30 days. It is loaded once per voice session and reloaded after an evaluation
  saves or a new conversation starts, so replies normally add no database read.
- `/api/memories`: `GET /personal` (filters `kind`, `category`, `status`),
  `PATCH /personal/{id}` (`label`, `value`, `status`, `event_date`),
  `DELETE /personal/{id}`, `GET /mistakes` (`category`, `sort=frequent|recent`)
  and `DELETE /mistakes/{id}`. Lists use the shared page schema and `no-store`.

## Weekly progress report

The Personal page's **Refresh report** button calls `POST /api/progress/reports`.
`ProgressReportService` (`app/services/progress/`) then runs in the background:

1. Collect messages from the last 7 days (by message time) and measure exact
   metrics: words, fillers per 100 words, vocabulary variety, practice words
   used, corrections and repeat mistakes. Fewer than 20 learner messages or 300
   words gives an `insufficient` report without LLM calls.
2. Split sessions into segments of about `PROGRESS_REPORT_SEGMENT_TOKENS`.
3. Analyse each segment with one structured call (`prompts/progress_segment.md`,
   the background model, `PROGRESS_REPORT_CONCURRENCY` at a time, one retry).
   Quotes the learner did not say and unknown mistake patterns are dropped.
   Verified analyses are cached in `progress_segment_analyses` by segment,
   prompt version and model, so later refreshes only analyse new messages.
4. Aggregate in code (`app/domain/progress.py`): each skill's score and CEFR
   decimal (1.00 = A1 … 6.99 = C2) are means weighted by learner words and
   evidence. The overall CEFR is the mean of the skill levels (at least 3
   judged), so it always agrees with the breakdown. The shown level changes only when two reports at least 3 days
   apart measure the new level.
5. Build coaching evidence (`app/domain/progress_coaching.py`) from verified
   mistakes and weaknesses, retaining session identity even for cached analyses.
   Each finding counts distinct quoted examples per session; duplicates shared
   by a mistake and a weakness are not counted twice. These are selected findings,
   not exhaustive error totals or accuracy rates.
6. Write the study plan (`prompts/progress_report.md`): a short assessment, a
   note and a one-line action per skill, up to two strengths and up to three
   focus areas, most important first. A focus area is a broad ability ("Keep
   verb forms and tenses consistent") that groups one to four related evidence
   keys, with two or three practice exercises. Strengths must have verified
   quotes for their skill and cannot also be a focus. Unknown or reused keys and
   malformed plans are rejected and retried once. Quotes and counts are attached
   by code, not written by the model, and nothing is invented when verified
   findings are absent. The writer sees displayed and measured CEFR values,
   never the full raw transcript.
7. Compute each skill's role (focus, keep practising, strength) and share of
   practice time in code: focus skills get the most time (the first focus area
   most of all), strengths the least, in steps of 5% summing to 100.
8. Save `skill_plan`, `strengths` and `focus_areas` to `progress_reports`
   (migration `c5d8e2a7f310`). Older reports keep their scores and levels for the
   history chart; their earlier narrative was removed, so refresh to get a plan.

A refresh with no new learner message returns the latest report only when its
report prompt version and model also match, so older reports can be regenerated
without new practice. Report prompt versioning is separate from segment prompt
versioning, so a study plan change reuses valid segment analyses. One report
runs at a time (`409` otherwise). If segments holding more than 30% of the
learner's words fail, the report fails rather than mislead. Reports left running
by a restart are marked failed at startup.

The Personal page shows the level and skill levels first, then the study plan:
the assessment, a table of skills with their role, practice time and action,
what's working, and the focus areas to fix first with how to practise them.
Quoted examples with corrections, strength quotes, skill notes and the history
chart are under Detailed report. Copy report exports the same content with all
metrics and history.

Endpoints: `GET /api/progress/reports/latest` (`latest`, `running`, `failed`),
`POST /api/progress/reports` (`202` started, `200` unchanged) and
`GET /api/progress/reports?limit=` (completed history for the chart).

## Vocabulary and seed data

`/api/vocabulary` stores the learner's words, phrasal verbs, phrases and idioms
in `vocabulary_items`. Besides the definition and example, each item can have a
`category` (a slug from `app/domain/vocabulary.py`), a `cefr_level` (A1–C2) and
up to three `synonyms` stored as JSONB `[{"term", "note"}]`. Synonyms are for
recognition only; they are not separate items, but search matches them.

Table endpoints share the schemas in `app/schemas/pagination.py`: `PageQuery`
(`page` from 1, `page_size` 1–100, unknown query parameters rejected) and
`Page[T]` (`items`, `total`, `page`, `page_size`, `total_pages`).

- `GET /api/vocabulary` returns `Page[VocabularyItemResponse]`, filtered by
  `status`, `item_type`, `category`, `cefr_level` and `search`, sorted by
  `sort_by` (`created_at`, `updated_at`, `term`, `cefr_level`, `category`) and
  `order`. Empty values sort last; ties fall back to the term, so pages are stable.
- `GET /api/vocabulary/stats` returns totals (practicing, C1–C2, added in the
  last 7 days) and counts by category and level for the summary cards.
- `POST /api/vocabulary/bulk` with `{"action": "activate" | "deactivate" |
  "archive", "ids": [...]}` (1–100 distinct ids) changes several items at once
  and reports how many actually changed.
- `POST /api/vocabulary/define` drafts all fields with the LLM.

Schemas for these routes live in `app/schemas/vocabulary.py`.

Starter vocabulary (~700 B2–C1 items) lives in `seeds/vocabulary/`. Load it
when you want it; see `seeds/README.md` for the file format and how the words
were chosen:

```sh
.venv/bin/python scripts/seed.py vocabulary
```

### Live vocabulary suggestions

During a conversation the session panel shows the 5–8 saved items that best fit
what the learner is likely to say next, each with a sentence they could say.

- Every live item has a meaning vector (`vocabulary_items.embedding`,
  pgvector `vector(1536)`) from `EMBEDDING_MODEL`
  (`openai/text-embedding-3-small` through OpenRouter or OpenAI). It is
  written when an item is created or its meaning changes, after seeding, and at
  startup for any item still missing one. A failed embedding never fails a save.
- After each tutor reply, `VocabularySuggester` runs in the background:
  the background model describes the situation and the learner's likely
  reply (`prompts/vocabulary_scenario.md`). When the topic has not changed it
  stops there; otherwise the description is embedded, the
  `VOCABULARY_SHORTLIST` closest items are found with pgvector (items being
  practised rank slightly higher), and the model picks up to
  `VOCABULARY_SUGGESTIONS_MAX` with examples (`prompts/vocabulary_suggestions.md`).
- Suggestions are saved in `sessions.vocabulary`, sent as
  `vocabulary.suggestions` and restored in `session.ready.vocabulary`. They are
  also the tutor's vocabulary context; before the first suggestions the tutor
  gets the most recently changed active items.
- When the learner says a suggested item (common inflections and split phrasal
  verbs count), it is ticked and left out of later searches in that session.
- **Regenerate** sends `vocabulary.regenerate` over the session socket. It uses
  the latest `VOCABULARY_SUGGEST_MESSAGES` messages, bypasses the unchanged-topic
  shortcut, and excludes the current suggestions as well as used items to find
  different saved words. `vocabulary.regeneration` reports `running`, `completed`,
  `empty`, or `error`; success follows persistence and the usual suggestions event.
  Empty results and failures keep the previous words. A manual request runs in
  the background; duplicate requests and automatic refreshes do not interrupt it.
- Any failure keeps the current suggestions and is logged as
  `vocabulary.suggestions.failed` with the step that failed.

## Latency logging

Voice events use the shared `AppLogger` through `app.lib.logger`; the
`app_logger.event()` and opt-in `app_logger.content()` methods provide the
canonical logging API. Structured events include STT duration, LLM first-text and
generation timing, Kokoro first PCM and segment duration, and total turn timing.
`audio_bytes` and the writer enqueue boundary are logged without logging audio
content or provider response bodies.

The application logger installs one JSON output handler so INFO-level timings
are visible under Uvicorn's default logging configuration. Repeated setup does
not duplicate output. Speech cancellation is bounded by
`VOICE_TTS_CLEAR_TIMEOUT_SECONDS`; an adapter that exceeds the deadline is
retired before another turn can use it.

`VoiceProviderRuntime` (`app/bootstrap.py`) owns the warmed local transcription model and shared LLM/HTTP clients for one
application lifespan and injects bound factories into sessions. Startup failures and shutdown
close those clients; separate application instances do not share module-global
provider clients.

Install test/lint tools with `.venv/bin/python -m pip install -r requirements-dev.txt`.
Run backend checks from this directory with:

```sh
.venv/bin/python -m pytest
.venv/bin/python -m ruff check .
.venv/bin/python -m ruff format --check .
```

## Active practice time (protocol v1)

After `alembic upgrade head`, `sessions.duration_seconds` is a non-null integer
with default zero. It stores cumulative active speaking/listening time, never
`ended_at - started_at`. The migration backfills nulls and preserves non-null
legacy values; review legacy elapsed-time data before interpreting it as measured
active practice. Downgrade removes the default and restores nullable behavior
without deleting accumulated values. Explicit completion sets `ended_at`.

`session.ready` adds `duration_seconds` and `capabilities.active_time`, retaining
history, audio settings and existing capabilities. Clients should send
`session.duration.update` only when ready advertises `active_time: true`, with the bound
`session_id`, `database_session_id`, `protocol_version: 1`, and cumulative whole
`duration_seconds` (integer 0–2147483647). PostgreSQL atomically stores the greater
of its saved total and the reported total. `session.duration.saved` returns the
actual total **after commit**. `session.duration.error` is nonfatal and includes a
safe message plus `database`, `invalid_timing`, `session_inactive`, or `writer_lost`
code. Timing errors never cancel a tutor reply.

A single-process registry grants one timing writer per durable session before
ready. A second open socket receives `session.error` with `session_in_use`.
Claims, release and database writes share a lock, preventing an old writer from
committing after ownership changes. Multiple workers/servers require shared
ownership coordination before deployment.

Stop/reset require the same identifiers and final `duration_seconds`.
The final total, completed status and `ended_at` commit atomically. Missing or
mismatched timing fields are rejected without completing or resetting the session. A final saved event adds `final: true`
and `action: 'session.stop'` or `'session.reset'`. Stop drains this acknowledgement
before closing. Reset acknowledges the old ID and sends a new ready event with a
new durable ID and its own zero baseline. A failed final transaction does neither.
Stopping the microphone and transport disconnects leave the durable session active.

The browser measures confirmed positive VAD frames (including initial tentative
frames after confirmation), excluding pre-padding, rejected noise and silence.
Web Audio tracks rendered scheduled PCM spans on its audio clock, excluding gaps,
future buffers and suspended clock time. Replay tracks audible media events on a
monotonic clock, excluding autoplay failure, buffering and seeks. Speech and
playback intervals are merged before rounding the cumulative total down.

Checkpoints target five seconds and activity boundaries, with one request in
flight and a latest-total retry timeout doubling from 5 to at most 30 seconds.
The small `voice.active-time.v1:<database-session-id>` local-storage record contains
only fractional total and last acknowledged seconds. Reconnection uses the greater
of cached and database totals, retries pending recovered progress before new
activity, and never reconstructs time from wall-clock elapsed duration. Storage
failure falls back to memory and server saves. Navigation attempts a final flush;
page exit and crashes can lose progress, and throttling makes the save cadence a
target rather than a guaranteed loss bound. This is client-reported practice,
not a billing clock.

Run timing contracts and isolated, rolled-back PostgreSQL migration/storage tests:

```sh
.venv/bin/python -m pytest tests/test_active_time.py -q
RUN_POSTGRES_TESTS=1 .venv/bin/python -m pytest tests/test_active_time.py -q
cd ../frontend && npm test && npm run lint && npm run build
```

Use real learner recordings and device/browser playback to calibrate VAD estimates
before calling this feature production-ready.
