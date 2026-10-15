# Weekly Progress Report: Implementation Plan

Status: implemented (migration `b7e3c9d1f4a2`). Updated 15 October 2026.

A **Refresh** button on the Personal page generates a report from the last 7
days of conversation. It produces the CEFR level card, the skill scores card
and a short summary shown on hover. The work is too large for one LLM call, so
it runs as a pipeline: each session is analysed separately into a fixed
schema, the code combines those analyses into the scores, and a final call
writes the summary.

## 1. Decisions

| Topic | Decision |
| --- | --- |
| Period | Rolling last 7 days, by **message** time (resumed old sessions count only for this week's messages). |
| Skills | 5 necessary skills: Grammar, Vocabulary, Naturalness, Coherence, Fluency. Pronunciation and interaction are not scored. |
| CEFR | A decimal 1.00–6.99: A1 = 1.x … C2 = 6.x. The whole number is the level; the decimal part is progress through it. The overall level is the mean of the five skill levels, so it always agrees with the breakdown. |
| Model | `openai/gpt-6-luna` through OpenRouter, set by `PROGRESS_REPORT_MODEL` (separate from the tutor's `LLM_MODEL`). |
| Who decides the numbers | **Code.** LLM calls judge each session; the code averages those judgements into the final scores. The last LLM call only writes the text, so it cannot change or invent numbers. |
| Runs | In the background. Refresh returns at once; the page shows "Generating…" until the report is ready. |
| Unchanged data | If no new learner message arrived since the last report, Refresh returns the saved report instead of generating a new one. |
| Existing features | The 5-message live evaluation and mistake-group counting stay as they are. |

## 2. Pipeline

```text
Refresh (POST /api/progress/reports)
  │
  ├─ 1. Collect      code   messages from the last 7 days, grouped by session
  ├─ 2. Measure      code   exact metrics: words, fillers, variety, practice words, repeat mistakes
  ├─ 3. Segment      code   split long sessions into segments that fit one call
  ├─ 4. Analyse      LLM ×N one call per segment → SegmentAnalysis (parallel, cached)
  ├─ 5. Verify       code   drop quotes the learner did not say, unknown patterns, bad values
  ├─ 6. Aggregate    code   weighted skill scores and CEFR decimal
  ├─ 7. Write        LLM ×1 summary, strengths, focus areas, next steps from the aggregated data
  └─ 8. Save         code   one report row; the Personal page reads the latest
```

### Step 1 — Collect

- Messages with `created_at` in `[now − 7 days, now]`, grouped by session and
  ordered by `sequence_number`. Tutor messages are included as context.
- **Minimum evidence:** at least 20 learner messages and 300 learner words.
  Otherwise the report is saved with status `insufficient` and the page shows
  "Not enough practice in the last 7 days" (no LLM calls).

### Step 2 — Measure (no LLM)

Exact numbers, per segment and for the week:

| Metric | How |
| --- | --- |
| Learner messages, learner words | Count over learner messages |
| Average words per message | Words ÷ messages |
| Vocabulary variety | Moving-average type–token ratio over 50-word windows (stable for any length) |
| Filler rate | `uh`, `um`, `er`, `erm`, `hmm` per 100 learner words |
| Practice words used | Active vocabulary items (and synonyms) found in learner text, normalized |
| Repeat mistakes | Correction-card items this week whose `pattern` already existed in `mistake_patterns` before the week |
| Corrections this week | Correction-card items in this week's tutor messages, by pattern |

These appear as small facts on the page and are passed to the LLM calls as
context. They never come from the LLM.

### Step 3 — Segment

- One segment per session, unless its text is above about 6,000 tokens
  (estimated as characters ÷ 4). Long sessions are split at message
  boundaries into segments of that size, with the 2 previous messages repeated
  as context.
- A segment smaller than 3 learner messages is merged with the next segment of
  the same session, or skipped if it is the only one (too little evidence).

### Step 4 — Analyse each segment (LLM, map)

Prompt: `backend/prompts/progress_segment.md`. Input: the segment transcript
labelled `learner:` / `tutor:`, the segment's metrics, and the rubric.
Output schema (`SegmentAnalysis`, strict JSON schema):

```json
{
  "evidence": "low | medium | high",
  "skills": {
    "grammar":     {"score": 0-100 | null, "cefr": 1.00-6.99 | null, "note": "one sentence"},
    "vocabulary":  {...},
    "naturalness": {...},
    "coherence":   {...},
    "fluency":     {...}
  },
  "strengths":   [{"skill": "...", "quote": "learner's exact words", "note": "..."}],
  "weaknesses":  [{"skill": "...", "quote": "...", "better": "...", "note": "..."}],
  "mistakes":    [{"pattern": "<closed pattern list>", "said": "...", "better": "...", "why": "..."}],
  "vocabulary_notes": [{"word": "...", "note": "used well | misused | could use"}],
  "topics": ["..."],
  "summary": "1–2 sentences about this segment"
}
```

Rules in the prompt:

- Judge only learner lines; tutor lines are context.
- `null` when a segment gives too little evidence for a skill (short answers).
- Up to 3 strengths, 5 weaknesses, 10 mistakes, 5 vocabulary notes.
- Use the CEFR descriptors in section 4 for every `cefr` value.

Runs with at most 3 calls at a time (`PROGRESS_REPORT_CONCURRENCY`), one retry
per failed call, 60-second timeout each.

**Cache:** each analysis is stored with its session ID, first and last message
sequence number and `prompt_version`. A later refresh reuses analyses whose
messages did not change, so only new or extended sessions are sent again.

### Step 5 — Verify (code)

- Every `quote` / `said` must appear in that segment's learner messages
  (`app/domain/evidence.quoted_from`); otherwise the item is dropped.
- Mistake `pattern` must be in `app/domain/mistakes.PATTERN_KEYS`.
- Scores are clamped to 0–100, CEFR values to 1.00–6.99.
- A segment whose call failed twice is excluded. If excluded segments hold more
  than 30% of the week's learner words, the report fails ("Could not analyse
  enough of your week. Try again.") instead of showing a partial result.

### Step 6 — Aggregate (code)

For each skill:

```text
weight(segment) = learner_words × evidence_factor     (low 0.5, medium 1.0, high 1.2)
skill_score     = Σ(score × weight) / Σ(weight)        over segments where the skill is not null
skill_cefr      = same, using cefr
week_cefr       = mean of the skill CEFR values (needs at least 3 judged skills)
```

- A skill with no scored segment is `null` and shows "Not enough evidence".
- **Change** = this score − the previous completed report's score.
- **Displayed level (no flip-flopping):** the card's level changes only when
  `week_cefr` has crossed a level boundary in **two consecutive reports at
  least 3 days apart**. Until then it keeps the previous level and shows
  progress capped at 99% (or 0% when dropping). The raw `week_cefr` is always
  stored.
- `pattern_counts`: mistakes from all segments counted by pattern (top 5).

These functions are pure (`app/domain/progress.py`) and fully unit-tested.

### Step 7 — Write the report text (LLM, reduce)

Prompt: `backend/prompts/progress_report.md`. Input: the aggregated numbers,
metrics, top patterns, segment summaries, verified strengths and weaknesses,
and the previous report's numbers and summary (for "what changed"). **No raw
transcript.**

Output schema (`ReportText`):

```json
{
  "summary": "2–3 sentences for the hover card",
  "skill_notes": {"grammar": "one sentence", "...": "..."},
  "level_note": "why this level, and what reaching the next level needs",
  "strengths":  [{"title": "...", "example": "learner quote"}],
  "focus_areas": [{"title": "...", "example": "learner quote", "better": "..."}],
  "next_steps": ["one concrete practice suggestion", "..."]
}
```

Up to 3 strengths, 3 focus areas and 3 next steps. The prompt states the
numbers and forbids contradicting them. Examples are verified like step 5.

### Step 8 — Save

The report row is updated to `completed` with all fields. On any unhandled
failure it becomes `failed` with a safe message; the previous completed report
stays on screen.

## 3. The five skills

| Skill | Measures | Not this |
| --- | --- | --- |
| Grammar | Accuracy and variety of structures | Word choice |
| Vocabulary | Range and precision of words chosen | How words combine |
| Naturalness | Idiomatic, native-like phrasing and word combinations | Single wrong words |
| Coherence | Organisation and linking of ideas | Sentence-level grammar |
| Fluency | Complete thoughts, few restarts and fillers, extended answers (from text) | Speed, accent |

The skills live in one list in `app/domain/progress.py` (key, label,
description). The prompts and the schemas are generated from it, and the
frontend renders whatever list a report contains, so adding a skill later is a
change to that list and the rubric only.

## 4. CEFR rubric (in the segment prompt)

Short descriptors per level for each skill, based on the CEFR "qualitative
aspects of spoken language use" table, adapted to transcripts:

| Level | Summary the model scores against |
| --- | --- |
| A1 (1.x) | Isolated words and memorised phrases; frequent basic errors. |
| A2 (2.x) | Simple sentences on familiar topics; basic connectors (and, but, because); errors common. |
| B1 (3.x) | Connected speech on familiar topics; noticeable errors and translation-like phrasing; limited range. |
| B2 (4.x) | Clear, detailed answers; good control with occasional errors; some complex structures; some unnatural phrasing. |
| C1 (5.x) | Fluent and well organised; wide range including idiomatic language; errors rare and minor. |
| C2 (6.x) | Precise, nuanced and natural; idioms and fine distinctions used correctly; virtually no errors. |

The decimal places the learner inside the band: `4.2` is early B2, `4.8` close
to C1. The full per-skill rubric text goes in the prompt file.

## 5. Data model (one migration)

**`progress_reports`**

| Column | Type | Notes |
| --- | --- | --- |
| `id` | UUID | |
| `status` | varchar(16) | `running`, `completed`, `insufficient`, `failed` |
| `period_start`, `period_end` | timestamptz | the 7-day window |
| `last_message_at` | timestamptz | newest learner message included; decides "unchanged" |
| `session_count`, `learner_messages`, `learner_words` | int | coverage |
| `cefr` | numeric(3,2) | raw weekly CEFR decimal |
| `display_cefr` | numeric(3,2) | after the no-flip-flop rule |
| `skills` | JSONB | `[{key, label, score, cefr, change, note}]` |
| `metrics` | JSONB | step 2 numbers |
| `top_patterns` | JSONB | `[{pattern, label, count}]` |
| `summary`, `level_note` | text | |
| `strengths`, `focus_areas`, `next_steps` | JSONB | |
| `model`, `prompt_version` | varchar | for comparing reports after prompt changes |
| `error` | varchar(300) | safe message when failed |
| `created_at`, `completed_at` | timestamptz | |

Index on `(status, completed_at DESC)`. A partial unique index allows only
one `running` report at a time.

**`progress_segment_analyses`** (cache for step 4)

| Column | Notes |
| --- | --- |
| `id` | UUID |
| `session_id` | FK → sessions, `ON DELETE CASCADE` |
| `first_sequence`, `last_sequence` | the segment's messages |
| `prompt_version`, `model` | |
| `learner_words` | for weighting |
| `analysis` | JSONB, the verified `SegmentAnalysis` |
| `created_at` | |

Unique on `(session_id, first_sequence, last_sequence, prompt_version, model)`.
Rows older than 30 days are deleted when a report runs.

## 6. API

| Route | Behaviour |
| --- | --- |
| `POST /api/progress/reports` | Starts a report. `202 {id, status: "running"}`. Returns `200` with the latest report when nothing changed, and `409` with the running report's ID if one is already running. |
| `GET /api/progress/reports/latest` | Latest completed (or insufficient) report, plus `running` if one is in progress. `204` when none exists yet. |
| `GET /api/progress/reports?limit=12` | Completed reports, newest first, for the Progress chart and milestones. |

The background task runs under the application's `TaskSupervisor`, so it
survives a page reload and stops cleanly on shutdown (a stopped task leaves
the report `failed`, and the next refresh starts again). No transaction is
held during LLM calls.

## 7. LLM client changes

`LlmClient.complete_json` gains optional `model` and `max_tokens` arguments
(default: today's behaviour). The OpenRouter adapter:

- uses the given model (`PROGRESS_REPORT_MODEL`);
- sets `max_tokens` (segment 8,000, report 6,000; reasoning models spend part of it before answering);
- rejects `finish_reason == "length"` as `LlmJsonError`, so a cut-off answer is
  retried instead of saved.

New settings, validated at startup: `PROGRESS_REPORT_MODEL`
(default `openai/gpt-6-luna`), `PROGRESS_REPORT_CONCURRENCY` (3),
`PROGRESS_REPORT_SEGMENT_TOKENS` (6000), `PROGRESS_REPORT_TIMEOUT_SECONDS` (60).

## 8. Frontend (Personal page)

- **Header:** "Refresh report" button, plus "Covers Oct 8–15 · 6 sessions ·
  generated 2 h ago".
- **While running:** the button shows "Generating…" and the page polls
  `/latest` every 3 seconds (stopped when the page closes); the previous report
  stays visible.
- **CEFR card:** from `display_cefr` — level, "% through", "% to next level",
  A1–C2 scale. A **Popover** on hover shows `summary` and `level_note`.
- **Skill scores card:** renders `skills` (any number), score, change arrow,
  and the skill's `note` in a Tooltip.
- **Facts row:** words spoken, filler rate, practice words used (from `metrics`).
- **Overview tab:** strengths, focus areas (with "you said → better") and next
  steps from the report.
- **Progress tab:** chart and milestones from report history instead of
  preview data.
- **States:** no report yet ("Generate your first report"), insufficient
  practice, failed (error with Retry). The Preview tags are removed from the
  cards that become real.

## 9. Backend code layout

| File | Responsibility |
| --- | --- |
| `app/domain/progress.py` | Skills list, CEFR scale and display rule, aggregation and metric functions (pure) |
| `app/contracts/progress.py` | Report and segment records, safe errors |
| `app/models/progress.py` | The two tables |
| `app/repositories/progress.py` | Window messages, report rows, segment cache |
| `app/services/progress/collector.py` | Steps 1–3: collect, measure, segment |
| `app/services/progress/analyser.py` | Steps 4–5: segment calls, verification, cache use |
| `app/services/progress/writer.py` | Step 7: report text call |
| `app/services/progress/pipeline.py` | Orchestrates steps 1–8, status updates, task start |
| `app/schemas/progress.py`, `app/api/progress.py` | Routes and public shapes |
| `prompts/progress_segment.md`, `prompts/progress_report.md` | Prompts with the rubric |
| `alembic/versions/…_progress_reports.py` | Migration |

## 10. Cost and time

For a typical week of 6–10 sessions: 6–12 segment calls (3 at a time) plus one
report call, about **30–90 seconds** the first time. A refresh later in the
week only re-analyses sessions with new messages, so it is usually 10–30
seconds.

## 11. Tests

- **Domain:** aggregation weights, nulls, clamping, CEFR → level/progress, the
  no-flip-flop rule, every metric (fillers, variety, practice words).
- **Collector:** 7-day window by message time, minimum evidence, segmentation
  of long sessions with context overlap, small-segment merge.
- **Analyser:** fake LLM; quote verification, unknown patterns dropped, cache
  hit and miss, retry, failure threshold.
- **Writer:** numbers passed through unchanged; unverified examples dropped.
- **Pipeline:** unchanged-data shortcut, one running report at a time, failure
  keeps the previous report, task cancellation marks `failed`.
- **API:** status codes, schema shapes, `no-store`.
- **LLM adapter:** model and `max_tokens` passed; `length` finish rejected.
- **PostgreSQL (opt-in):** migration, constraints, cache uniqueness, cascade.
- **Frontend:** report-to-card mapping, polling start/stop, empty, insufficient
  and failed states.

## 12. Build order

1. Domain: skills, CEFR scale, aggregation, metrics (with tests).
2. Migration, models, repository.
3. LLM client `model` / `max_tokens` / truncation handling.
4. Collector and metrics.
5. Segment prompt, analyser, verification, cache.
6. Report prompt and writer.
7. Pipeline, background task, API.
8. Frontend: refresh button, polling, cards, tabs.
9. Run on real weeks of conversations; tune the rubric and the evidence
   factors before removing the Preview labels.

## 13. Open points

- Whether the 5-message live evaluation should later use the same five skills,
  so the in-session panel and the weekly report agree.
- Whether to keep reports for a fixed period or forever (they are small).
- Calibration: compare the first reports against your own sense of your level
  or a known test result, then adjust the rubric wording.
