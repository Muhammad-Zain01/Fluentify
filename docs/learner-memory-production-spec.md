# Learner Memory

Status: implemented (migration `a1d4f6c8e2b7`). Updated 15 October 2026.

- **Personal memory.** Facts about you, your goals, teaching preferences and
  upcoming events, extracted by the existing five-message evaluation.
- **Mistake memory.** Recurring mistake groups (for example subject–verb
  agreement) with a count and your latest examples, counted from the tutor's
  correction cards.

Both are shared by all conversations and given to the tutor as context.

## 1. Latency: what this costs a live reply

Measured on recent turns in `backend/logs/voice.log`:

| Step | Time today |
| --- | ---: |
| Load tutor context (vocabulary) and build the prompt (`tts_ready → llm_start`) | 4–6 ms |
| LLM first text (`llm_first_text_ms`) | 7,000–10,000 ms |
| Message insert after the reply | a few ms, after the audio is generated |

Where memory work happens and whether you can feel it:

| Memory work | Runs on the reply path? | Expected cost |
| --- | --- | --- |
| Extraction (personal facts, evaluator mistakes) | No. Same background task as today's scoring; the conversation never waits for it. | 0 ms for the reply |
| Saving extraction results | No. Background transaction. | 0 ms for the reply |
| Capturing correction-card mistakes | After the reply, in the same transaction that stores the tutor message. | ~1–3 ms, after audio is already generated |
| Reading memory for the tutor prompt | Yes, once per reply unless cached. | ~1–3 ms per query; cached per session, so usually 0 |
| Extra prompt text (~300–600 tokens) | Yes. | Small; the prompt is already ~2,500–3,500 tokens |

Rules that keep it that way:

1. Never call an LLM on the reply path for memory. Extraction stays in the
   background evaluation; card capture is plain code.
2. Cache the memory context per voice session. Load it when the session starts
   and refresh it only after a background evaluation saves new memory. This also
   keeps the prompt prefix stable, so provider prompt caching (2,354 cached
   tokens in the logged turns) keeps working.
3. Bound the read with a timeout (like `ActiveVocabularyContext`, 2 s). If memory
   cannot be read, the reply continues without it.
4. Put the memory block after the fixed system prompts and before the
   conversation history.

The real latency today is the LLM's time to first text (the logged turns spent
128–514 reasoning tokens). Memory does not change that, and it is a separate
topic.

## 2. Evaluation cadence: keep it, fix the batch selection

Before this change (`services/performance_tracker.py`, `repositories/sessions.py`):

- Every 5th committed learner message starts a background evaluation.
- It reads the **latest 10 messages** (both roles), or all of them when fewer
  exist.
- A new batch **cancels** an evaluation still running from the previous batch.
- `evaluated_through` is set to the highest sequence number in that window.

This works for scores, but memory needs every learner message examined once:

- Cancelling a running evaluation loses that batch's findings.
- "Latest 10 messages" is not "the 5 learner messages since the last check".
  Interrupted or failed tutor replies can make 10 messages contain more learner
  lines (re-checking old ones), and catching up after a failure skips older ones.

Implemented change:

1. Keep the trigger: every 5 learner messages; tutor messages do not count.
2. Replace "latest 10" with **the next batch after the checkpoint**: up to 5
   learner messages with `sequence_number > evaluated_through`, the tutor
   replies between them, and earlier messages as context until the request
   holds `PERFORMANCE_WINDOW` (10) messages. With normal alternating turns this
   is the same ~10 messages as before.
3. Mark only batch messages as assessable. Context lines are labelled and can
   never be the source of a memory or mistake.
4. Do not cancel a running batch. Run one batch at a time per session; when it
   finishes, start the next one if 5 more learner messages are waiting.
5. Set `evaluated_through` to the last message in the assessed batch, saved in
   the same transaction as the memory rows. If the save fails, the checkpoint
   does not move and the batch is retried on the next learner message or
   session resume.
6. On resume, start immediately when 5 or more learner messages are pending.
7. Not yet done: a conversation that ends with 1–4 unassessed learner
   messages is assessed only when it is resumed and reaches a full batch.

Scores, summary and the `sessions.performance` JSON shape stay the same, so the
frontend performance panel needs no change.


## 3. Personal memory

### What is stored

| Kind | Examples |
| --- | --- |
| `fact` | Profession, employer, city, native language, family, a project, an interest |
| `goal` | "Prepare for job interviews" |
| `preference` | "Correct me after I finish speaking" |
| `event` | "Job interview on 23 October" |

Not stored: name, voice, daily goal and level (they come from settings);
role-play, hypotheticals and facts about other people; secrets.

### Keys

Every memory has a key `<area>.<slug>`. The area decides kind and category, so
the evaluator only chooses the key (`app/domain/memory.py`):

| Area | Kind | Category |
| --- | --- | --- |
| `work` | fact | work |
| `education` | fact | education |
| `people` | fact | family_people |
| `location` | fact | location |
| `language` | fact | language_background |
| `interest` | fact | interests |
| `life` | fact | life_events |
| `event` | event | life_events |
| `goal` | goal | learning |
| `preference` | preference | feedback |

Single facts always use the same key, so a new statement updates the old one:
`work.profession`, `work.employer`, `work.experience_years`, `education.level`,
`education.field`, `location.city`, `location.country`, `language.native`.

### Extraction and saving

- The evaluator response has a `memories` array: `memory_key`, `label`,
  `value`, `evidence` and `event_date`. The prompt lists the areas from the
  domain and includes today's date for relative dates.
- A candidate is kept only when its key is valid and its `evidence` quotes a
  new learner message in the batch (context lines never count). One bad
  candidate is dropped without losing the assessment.
- Memories are saved in the same transaction as the performance snapshot. A
  stale snapshot saves neither.
- Same key again: `last_confirmed_at` is refreshed; a changed value or date also
  sets `updated_at`. A manually edited row is never overwritten.

## 4. Mistake memory

- The pattern list lives in `app/domain/mistakes.py` (grammar, vocabulary and
  fluency groups, plus `other_grammar`, `other_vocabulary`, `other_fluency`).
  Every key is unique, so the category follows from the key. Adding a pattern
  needs no migration.
- Correction card items have an optional `pattern` (old cards stay valid). The
  card prompt asks for one on every item; the frontend card check accepts it.
- When the tutor message is saved, each item that names a pattern and quotes
  the learner's last message adds 1 to its group, once per group per message,
  and becomes the newest of the 5 kept examples. This runs in the same
  transaction as the message, inside a savepoint: a memory failure is logged
  and never loses the message. Because each message is saved once, nothing is
  counted twice and no message reference is needed.
- The five-message evaluation still lists mistakes for the score panel, but it
  does not add to these counts.

## 5. Tutor context

`MemoryContext` adds one system message, marked as data: active memories
(past events left out, up to 20) and the 3 most frequent mistake groups seen in
the last 30 days, each with one recent example. It is loaded once per voice
session, reloaded after an evaluation saves or a new conversation starts, and a
storage failure or 2-second timeout means no memory for that reply.

## 6. Database schema

**`personal_memories`**

| Column | Notes |
| --- | --- |
| `id` | UUID |
| `kind` | fact, goal, preference, event |
| `category` | work, education, family_people, location, interests, language_background, life_events, learning, feedback |
| `memory_key` | unique, `<area>.<slug>` |
| `label`, `value` | ≤ 80 and ≤ 300 characters |
| `evidence` | the learner's words |
| `status` | active, completed, past |
| `event_date` | optional |
| `manually_edited` | protects manual edits |
| `created_at`, `updated_at`, `last_confirmed_at` | |

**`mistake_patterns`**

| Column | Notes |
| --- | --- |
| `id` | UUID |
| `category` | grammar, vocabulary, fluency |
| `pattern_key` | unique per category |
| `label` | readable group name |
| `occurrence_count` | learner messages with this mistake |
| `recent_examples` | latest 5: `said`, `better`, `why`, `seen_at` |
| `first_seen_at`, `last_seen_at`, `created_at`, `updated_at` | |

## 7. API

| Route | Purpose |
| --- | --- |
| `GET /api/memories/personal` | List; filter by `kind`, `category`, `status`; paginated |
| `PATCH /api/memories/personal/{id}` | Edit `label`, `value`, `status`, `event_date`; marks it manually edited |
| `DELETE /api/memories/personal/{id}` | Remove a memory |
| `GET /api/memories/mistakes` | Groups; filter by `category`; `sort=frequent` or `recent` |
| `DELETE /api/memories/mistakes/{id}` | Remove a group |

## 8. Later

- Assess a short ending batch (1–4 learner messages) when a conversation ends.
- Track correct uses and a status per mistake group (active, improving,
  mastered), and start practice from a group.
- A frontend page for memory and mistake groups.
- Optional suggestions (alternative cards) stored separately.
- A one-off backfill of older correction cards, which have no pattern.
- Pronunciation.
