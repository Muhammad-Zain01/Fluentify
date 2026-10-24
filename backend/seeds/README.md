# Seed data

Starter data that `scripts/seed.py` loads into the database. Each folder is one
kind of data; each JSON file inside it is validated before anything is written.

```sh
# from backend/, after `.venv/bin/python -m alembic upgrade head`
.venv/bin/python scripts/seed.py --dry-run     # validate and count only
.venv/bin/python scripts/seed.py vocabulary    # load the vocabulary seed
.venv/bin/python scripts/seed.py lessons       # validate the startup lesson library
```

Seeding is safe to repeat. Items whose term and type already exist are skipped,
including items the learner archived, so a removed word never comes back.
Seeded vocabulary is not practised by default; switch items on from the
Vocabulary page.

To add a new kind of seed data, create a folder here, add a loader in
`app/lib/seed_files.py`, and register it in `SEEDERS` in `scripts/seed.py`.

## Vocabulary (`vocabulary/`)

About 700 items aimed at a C1 speaking vocabulary. One file per category:

```json
{
  "category": "money",
  "description": "What this file covers and why.",
  "items": [
    {
      "term": "bargain", "item_type": "word", "part_of_speech": "noun", "cefr_level": "B2",
      "definition": "something bought for much less than its usual price",
      "example_sentence": "This jacket was a real bargain at half price.",
      "synonyms": [{"term": "good deal", "note": "informal"}]
    }
  ]
}
```

Items use the same fields and limits as `POST /api/vocabulary`
(`app/domain/vocabulary.py`). They inherit the file's `category` unless they set
their own. A term and type may appear in only one file. Definitions have no
final full stop; examples are full sentences.

### How the words were chosen

- **Target size.** Research linking vocabulary size to CEFR levels (Milton,
  2010; Milton & Alexiou, 2009) puts C1 at roughly 3,750–4,500 of the most
  frequent English lemmas known receptively, with about half of that used
  actively. A learner around B2 already knows most of the first 3,000, so this
  list fills the gap with the words that matter most for speaking rather than
  trying to cover all of them.
- **Level and frequency.** Items are mostly B2 and C1, judged the way the
  English Vocabulary Profile (Cambridge) and the Oxford 3000/5000 grade words:
  how frequent they are and how advanced the meaning is. Levels are our
  judgement against those frameworks, not copied from a licensed list.
- **Starting point.** The learner's `everyday-vocabulary-500` sheet. About 180
  of its 495 entries were dropped: A1–B1 words (often, rent, decide, create),
  niche jargon (throughput, edge case, triage, agnostic), rare literary words
  (wade, congregate, lonesome) and duplicates (coworker/colleague, keep up/keep
  up with). Two of its alphabetical lists stopped at "indicate" and
  "permission"; the rest of the alphabet was completed from high-frequency
  Oxford 5000 and Academic Word List items (`08-ideas.json`).
- **Added for C1 speaking.** These are areas that speaking descriptors
  (CEFR Companion Volume, IELTS "lexical resource") reward and the sheet lacked:
  - connectors grouped by purpose (`05-connectors.json`);
  - discussion language for agreeing, disagreeing politely and hedging
    (`04-opinions.json`);
  - stronger alternatives to the most overused words (`06-alternatives.json`);
  - common verb + noun and adverb + adjective collocations
    (`07-collocations.json`);
  - the topics C1 conversations usually cover: work, money, health,
    technology, society and environment, travel and education.
- **Synonyms** are for recognition and variety, not separate study items: at
  most three per word, preferring ones at or below the item's level, each with
  a note on how it differs (formality, strength, typical use).
- **Reading words** (`18-reading.json`) are kept but marked as their own low
  priority category, because they matter for novels more than conversation.
- **Idioms** are mostly left for a later seed, apart from a few very common
  ones that work as collocations.

## Lessons (`lessons/`)

The lesson library: foundation and curriculum files for each family (`fix`,
`grow`, `style`, `roleplay`). There are 480 seeded lessons: 32 foundation
lessons and 448 B2–C1 curriculum lessons. See [CURRICULUM.md](CURRICULUM.md)
for coverage, sequencing, vocabulary links and assessment rules.
Unlike vocabulary, lessons are **not** loaded into the database: the backend
reads and validates them at startup (`load_lesson_seed` in
`app/lib/seed_files.py`) and refers to them by id. Generated lessons are stored
in `custom_lessons`. Fields and family rules are defined by `LessonSpec` in
`app/domain/lessons.py`; each family's phases and teaching instructions are in
`prompts/lessons/<family>.md`.

```json
{
  "family": "fix",
  "description": "What this file covers.",
  "lessons": [
    {
      "id": "past-simple", "category": "grammar", "level": "A2", "minutes": 15,
      "title": "Telling stories in the past",
      "goal": "Talk about finished events with the past simple.",
      "rule": "Finished time takes the past simple. After did or didn't, use the base verb.",
      "patterns": ["verb_tense"],
      "examples": [{"said": "Yesterday I go", "better": "Yesterday I went", "why": "Finished time."}],
      "triggers": [{"label": "a time word in the question", "prompts": ["What did you do last Saturday evening?"]}],
      "success": {"uses": 8, "accuracy": 0.9}
    }
  ]
}
```

`triggers` are levels of questions that make the target necessary, from easy to
hard; the lesson moves up and down them to keep practice hard but doable.
Grow, style and role-play lessons list target `expressions`; style lessons add
`styles` and role-plays a `scenario` with goals.

Fix lessons about word choice can list `markers`, the words every target use
contains ("make", "made", "do", "did"…). The answer checker then counts only
uses that say a marker, or corrections that just swap one in, and the lesson
shows only past mistakes about those words.
