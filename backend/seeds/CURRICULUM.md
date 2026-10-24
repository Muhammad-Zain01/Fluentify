# Speaking curriculum

The library contains 480 seeded lessons. The original 32 lessons and their IDs
remain available for repair and foundation practice. Four `curriculum-*.json`
files add 448 B2–C1 lessons using the existing lesson families.

| Track | Lessons |
| --- | ---: |
| Vocabulary in context | 128 |
| Phrasal verbs | 24 |
| Advanced expressions | 48 |
| Precise verbs | 32 |
| Collocations | 32 |
| Challenging conversations | 96 |
| Tone and social judgment | 32 |
| Advanced grammar | 24 |
| Integrated challenges | 32 |

The full library has 317 C1, 140 B2, 14 B1 and 9 A2 lessons. These are authored
practice levels, not a claim that completing a lesson certifies a CEFR level.
All 712 seeded vocabulary entries, including the 88 entries typed as phrasal
verbs, occur in teaching and in a later application lesson. The 128 vocabulary
and 24 phrasal-verb teaching lessons each have five targets. Small category
remainders reuse earlier vocabulary instead of adding unrelated words.

## Loading and seeding

From `backend/`:

```sh
.venv/bin/python scripts/seed.py --dry-run
.venv/bin/python scripts/seed.py
```

`lessons` validates the files and prints coverage. The running backend reads
lessons at startup; lessons are not copied into a database table. Restart a
backend that does not watch seed changes. Vocabulary import is idempotent and
does not reactivate or recreate archived entries. A vocabulary item's lesson
reference is independent of its optional active-practice setting.

No new database columns or migrations are required. Attempt state, evidence,
review scheduling and generated lesson specifications retain their existing
JSON storage and repository transactions. Existing saved progress uses defaults
for new fields; the original lessons retain their existing mastery thresholds.

## Authoring

Each new lesson has `track`, `unit`, `sequence` and `prerequisites` metadata.
Prerequisites are lesson IDs, validated for missing references and cycles.
Teaching and application are separate tasks: an application adds objections,
competing priorities, qualification and an agreed next step.

Vocabulary references in seed files contain only the canonical term and type:

```json
"vocabulary": [{"term": "feasible", "item_type": "word"}]
```

The seed loader resolves the definition, example, level, part of speech and
synonyms from `seeds/vocabulary/`. It rejects unknown or overridden references.
Public lesson responses and generated lessons carry the resolved entries, so
teaching, assessment, detail previews and practice notes share the same meanings.
Lessons use `model_sentences` for correct usage models; they do not manufacture
learner mistakes to display as corrections.

## Teaching and assessment

Linked Grow lessons introduce every target in vocabulary cards, one or two per
reply. The runner records which vocabulary cards were actually saved; the Meet
phase cannot finish, or be skipped for time, until all targets are introduced.
The checker still assesses each learner message and saves evidence through the
existing runner. Assessment failures are visible and do not advance progress.

New expression lessons require `success.independent_distinct` in addition to
the normal use, variety and accuracy criteria. Independent targets count only
in the final check (Grow/Style) or scene (Role-play), without an open clue. The
assessor must identify a meaningful original sentence and unprompted choice,
using the intended meaning and construction. The domain verifies that a counted
term is present, supports inflections and split phrasal verbs, and rejects
exact repeated answers, bare target lists and off-task answers. The assessor
also rejects echoes of the tutor's last message. Guided uses remain practice
and cannot satisfy independent mastery. A fresh check resets independent
evidence; role-play replayed after failure resets its scene goals and
independent evidence.

Role-plays continue after achieving communicative goals if required language
has not yet been demonstrated. They still have the existing 12-answer scene
limit, debrief and replay. Failed cold reviews return to practice and restart
the review interval; successful reviews retain the existing 1, 3, 7, 14-day
interval progression. The runner serializes saves and acknowledges completion
only after its attempt, evidence and review commit successfully.

Target word lists remain visible throughout the lesson, with correctly used
items marked. Vocabulary notes, model sentences and rule panels are hidden
during the independent task; teaching cards are also blocked during that task.
Text entry, voice recording, automatic playback and replay use the existing
conversation implementation.

## Plans and browsing

New plans follow curriculum sequence and insert prerequisites before their
application lessons. Actual mistake needs can bring repair lessons forward.
Successfully completed lessons are excluded from new work, while due reviews
retain their existing scheduling. Only work that fits the requested window is
stored; a 30-day plan does not assign the entire library to its last day.
Lifetime attempt totals keep completion accurate after recent history exceeds
500 attempts, and active attempts remain resumable outside that window.

The existing lesson library supports track and CEFR filters, searches target
language as well as title/goal, and displays 18 library lessons per page.

## Verification

```sh
.venv/bin/python -m ruff check .
.venv/bin/python -m ruff format --check .
.venv/bin/python -m pytest
RUN_POSTGRES_TESTS=1 .venv/bin/python -m pytest tests/test_curriculum.py tests/test_lessons.py
```

`test_curriculum.py` checks complete vocabulary coverage, links, cycles,
independent evidence and simulated successful lesson/review flows for every
new lesson. Its opt-in PostgreSQL check rolls back API start, assessment
persistence, completion, resume, review progression and plan operations. These
deterministic provider fixtures test product rules; they do not establish the
quality of every possible model-generated conversation.
