# Learner Memory: Simple Local Implementation Plan

Status: plan only; this document does not implement the backend.

Updated: 14 October 2026. This replaces the earlier production architecture with the agreed local-project scope.

## 1. What we are building

One PostgreSQL `memories` table for this single-person English-learning app. Memory is stored automatically by default and shared across all of your conversations.

It stores:

- Long-term personal context: your profession, interests, background, and language background.
- Learning goals: what you want to learn and situations you want to prepare for.
- Teaching preferences: how you prefer to receive explanations or corrections.
- Mistakes detected by the existing evaluation after every five learner messages.

Personal context remains available across sessions until it is explicitly updated or deleted. Learning goals also remain stored when marked completed. Updating a record saves its latest value; this simple table does not maintain a separate revision history.

There is no learners table, login requirement, opt-in workflow, extraction job table, parent-child memory hierarchy, vector database, or separate mastery system in this version. Pronunciation can be added later.

## 2. Use the existing five-message evaluation

The current backend already has:

| Existing file | Responsibility |
| --- | --- |
| `backend/app/controllers/performance_tracker.py` | Starts background evaluation after every five learner messages |
| `backend/app/services/performance_evaluator.py` | Makes one structured LLM call and validates the assessment |
| `backend/app/services/llm.py` | Defines `LlmClient.complete_json` |
| `backend/app/lib/llm/openrouter.py` | Sends the structured request to OpenRouter |
| `backend/app/services/session_persistence.py` | Saves the session performance snapshot |
| `backend/app/services/voice_turn.py` | Assembles context for tutor replies |

Extend that existing evaluation instead of adding another extraction pipeline.

The cadence means five messages from you, not five combined tutor/user messages. The fifth, tenth, fifteenth, and subsequent learner messages trigger evaluation. A session containing fewer than five pending learner messages waits until the next batch; automatic final evaluation of a short session is outside this first version.

Each evaluation returns the existing scores/summary, detected mistakes, and any useful personal memories expressed in those messages. One call performs the assessment and memory extraction. No separate decision-model or Jev call is needed.

## 3. One simple table

| Column | Purpose |
| --- | --- |
| `id` | UUID record ID |
| `memory_type` | `personal_context`, `learning_goal`, `teaching_preference`, or `mistake` |
| `category` | Background/interest for personal context; grammar/vocabulary/fluency for mistakes |
| `memory_key` | Stable name for a fact slot, goal, or recurring mistake |
| `data` | Validated JSON details appropriate to the type |
| `source_message_id` | Optional reference to the message that supplied the evidence |
| `created_at` | When this memory was first saved |
| `updated_at` | When it was last updated |

Reference schema, to implement through Alembic:

```sql
CREATE TABLE memories (
    id UUID PRIMARY KEY,
    memory_type VARCHAR(32) NOT NULL,
    category VARCHAR(32) NOT NULL,
    memory_key VARCHAR(120) NOT NULL,
    data JSONB NOT NULL,
    source_message_id UUID REFERENCES messages(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (memory_type IN (
        'personal_context', 'learning_goal', 'teaching_preference', 'mistake'
    )),
    CHECK (jsonb_typeof(data) = 'object'),
    CHECK (length(memory_key) BETWEEN 1 AND 120)
);

CREATE UNIQUE INDEX uq_memories_context
    ON memories (memory_type, memory_key)
    WHERE memory_type <> 'mistake';

CREATE UNIQUE INDEX uq_memories_mistake_source
    ON memories (source_message_id, memory_key)
    WHERE memory_type = 'mistake' AND source_message_id IS NOT NULL;

CREATE INDEX ix_memories_type_category
    ON memories (memory_type, category);

CREATE INDEX ix_memories_mistake_key
    ON memories (category, memory_key)
    WHERE memory_type = 'mistake';
```

Generate UUIDs in Python, matching the existing models. Update `updated_at` explicitly on upsert. There is no learner ID or session foreign key required: the source message already belongs to a session, and all memories belong to you.

Deleting a conversation does not automatically erase long-term memory. The source reference becomes null, while the stored memory remains. Delete memory explicitly when you want to remove its content.

## 4. Personal memory examples

Personal context:

```json
{
  "memory_type": "personal_context",
  "category": "background",
  "memory_key": "profession",
  "data": {
    "label": "Profession",
    "value": "Software developer",
    "evidence": "I work as a software developer."
  }
}
```

Another context record could use `category = interest`, `memory_key = interest.travel`, and `value = Travel`. Separate interests can have separate keys.

Learning goal:

```json
{
  "memory_type": "learning_goal",
  "category": "speaking",
  "memory_key": "job_interviews",
  "data": {
    "label": "Prepare for job interviews",
    "value": "Explain my experience confidently in English interviews.",
    "status": "active",
    "evidence": "I want to prepare for job interviews."
  }
}
```

Teaching preference:

```json
{
  "memory_type": "teaching_preference",
  "category": "feedback",
  "memory_key": "correction_timing",
  "data": {
    "label": "Feedback timing",
    "value": "Give corrections after I finish speaking.",
    "evidence": "Please correct me after I finish."
  }
}
```

Use one row per fact slot or goal. Repeating a profession or the same goal updates its existing row rather than adding a duplicate. A newer clear statement can update an old value. Additional interests or different goals get different keys.

Only store personal statements you actually make. Role-play, hypothetical examples, and facts about someone else do not become your personal context. Name, voice, daily goal, and difficulty continue to come from settings rather than duplicated memory values.

Personal memory is long-term storage, not a claim that a fact can never change. Explicit corrections update it; goal status can become completed while the goal record remains stored.

## 5. What mistake memory stores

Keep the evaluator's current categories:

| Category | Examples |
| --- | --- |
| `grammar` | Past tense, articles, agreement, prepositions, question formation, word order |
| `vocabulary` | Wrong word meaning, borrow/lend confusion, incorrect word combinations |
| `fluency` | Incomplete thoughts, excessive repetition, unclear connections between ideas |

Fluency here is limited to evidence in the conversation text. It does not assess pronunciation, accent, audio timing, or speaking speed.

Each detected mistake has:

```json
{
  "memory_type": "mistake",
  "category": "grammar",
  "memory_key": "past_tense",
  "data": {
    "said": "Yesterday I go to the office.",
    "better": "Yesterday I went to the office.",
    "why": "Use the past tense for a completed action yesterday."
  }
}
```

Save another row when the same pattern appears in a different learner message. Its `memory_key` stays `past_tense`, so the app can group the examples as one recurring issue. Update the current prompt's instruction to summarize repeated errors once: the memory result needs one finding per source message/key, even when the same pattern appears in several messages in a batch.

Save every validated mistake returned by the assessment, not only the first mistake or a summary. One message can produce several rows when the mistakes have different keys. Multiple findings for the same key within one message collapse to one record; the repeat count therefore measures affected messages, not every individual grammatical occurrence.

Start with a small key mapping: `past_tense`, `articles`, `subject_verb_agreement`, `prepositions`, `question_formation`, `word_order`, `word_choice`, `collocations`, `incomplete_thought`, `repetition`, and `idea_connection`. More specific vocabulary keys, such as `borrow_lend`, can be added as needed. Normalize keys consistently and use the same key for equivalent patterns.

Do not treat missing transcript punctuation, obvious transcription artifacts, or an acceptable wording alternative as a definite mistake. Do not invent mistakes when there is insufficient evidence.

## 6. Group recurring mistakes without another table

Mistake rows already contain their category and key. Group them when reading:

```sql
SELECT category, memory_key, COUNT(*) AS affected_messages
FROM memories
WHERE memory_type = 'mistake'
GROUP BY category, memory_key
ORDER BY affected_messages DESC, category, memory_key;
```

Example result:

| Category | Mistake key | Affected messages |
| --- | --- | ---: |
| Grammar | Past tense | 4 |
| Grammar | Articles | 3 |
| Vocabulary | Borrow/lend | 2 |

Selecting a group returns its original sentences, corrections, explanations, and dates. No pattern parent row, persisted counter, confidence score, or progress percentage is required.

A frequent mistake suggests something useful to practice. These counts do not establish proficiency or improvement by themselves; we are not storing assessed correct attempts in this initial version.

## 7. Minimal changes to the LLM result

Keep the existing `LlmClient.complete_json` and OpenRouter adapter. Use the currently configured assessment model and API key; a separate memory model is optional later.

Extend the evaluator's internal structured result with:

- `memory_key` and `source_sequence_number` for each mistake.
- A `memories` array for personal context, learning goals, and teaching preferences, each with its type, category, key, data, and source sequence number.

The request must include message sequence numbers. Only new learner messages in the current five-message batch can create memories. Older messages and tutor replies are context only.

Example internal result:

```json
{
  "mistakes": [
    {
      "category": "grammar",
      "memory_key": "past_tense",
      "source_sequence_number": 9,
      "said": "Yesterday I go to the office.",
      "better": "Yesterday I went to the office.",
      "why": "Use the past tense for a completed action yesterday."
    }
  ],
  "scores": {
    "grammar": 65,
    "vocabulary": 70,
    "fluency": 60
  },
  "summary": "Past-tense mistakes recur in descriptions of previous events.",
  "memories": []
}
```

Validate this expanded internal result, then split it into the existing `PerformanceSnapshot` and memory records. Preserve the existing stored/UI performance shape: do not add memory-specific fields to historical snapshots or require frontend changes.

Extend `WindowMessage` with the persisted message ID so the service can resolve a source sequence to a real UUID. Verify that every quoted sentence actually appears in the identified learner message, not merely somewhere in the conversation. Reject invented sources and unsupported categories.

The current evaluator caps its mistake list at eight and summarizes repeated patterns. That is an assessment limit, not a memory-storage limit. Validate the expanded internal result without that silent slicing, save its full verified mistake list, and then convert to the existing performance snapshot, which can retain its display limit. Set an explicit bounded response budget and let truncation/schema failure retry the batch instead of treating a partial response as complete. Ensure the adapter rejects a token-limit finish reason if necessary. Even then, the LLM detects mistakes; it cannot guarantee identifying every possible error.

## 8. Save assessment and memory together

Background flow:

```text
Five committed learner messages
    -> existing performance evaluation task
    -> one structured assessment + memory extraction call
    -> verify sources and validate results
    -> save performance snapshot and all memory changes in one transaction
    -> notify the existing performance UI
```

Use the session's existing `performance.current.evaluated_through` as the processed checkpoint. Save memory inserts/upserts and that checkpoint atomically. If memory persistence fails, do not advance the checkpoint or acknowledge the new assessment as saved.

For mistake rows, insert using `ON CONFLICT DO NOTHING` on source message/key. For personal rows, upsert by type/key. This makes retries safe without counters or a separate job table.

An assessment containing no mistakes still saves its performance result and any personal memories. It does not create a dummy mistake record.

## 9. Simple scheduling and recovery

Retain background asyncio evaluation, but adjust the current tracker so a newer five-message batch does not cancel an unfinished earlier batch and lose its findings.

- Process one batch at a time per session. If more messages arrive during evaluation, process the next eligible batch afterward.
- Select the next five unprocessed learner messages, plus bounded tutor context. Do not select only the latest ten messages when catching up, because that can skip older pending messages.
- Set `evaluated_through` to the end of that assessed batch. Do not advance over unassessed learner messages.
- If duplicate tasks for a resumed session overlap, the existing session row lock and checkpoint check reject a stale save. Mistake uniqueness also prevents duplicate rows.
- After a network or storage failure, keep the checkpoint unchanged. Retry with a short bounded backoff; if still failing, retry on a later learner message or session resume.
- On resume, inspect persisted pending messages and start evaluation immediately when at least five remain. Do not require an extra message just to restart eligible work.
- Keep task references so an ordinary socket disconnect does not discard running work, matching the existing tracker behavior.

A full application crash can stop an in-flight task. Its unadvanced checkpoint lets the next session resume recover the batch. This local version does not run a separate unattended recovery worker for conversations that are never reopened.

## 10. Use memory in future tutor replies

Extend the existing tutor context provider to read:

- Active learning goals.
- Relevant teaching preferences.
- A few personal context records.
- Two or three recurring or recent mistake groups with a short correction example.

Stored context stays long-term even though only a small selection is sent in each prompt. The tutor can practice past tense through a conversation about your work rather than reading a list of every previous error.

Keep memory values as clearly marked data, not instructions that override the tutor prompt. Cap the added context so memory does not overwhelm conversation history. If the memory read fails, the normal tutor reply can continue without it.

## 11. Small API surface

Backend-only routes:

| Route | Purpose |
| --- | --- |
| `GET /api/memories` | List/filter memory by type and category; bounded pagination |
| `GET /api/memories/mistakes` | Group mistakes by category/key with affected-message counts |
| `GET /api/memories/mistakes/{key}` | List the saved examples for one mistake key, optionally filtered by category |
| `PATCH /api/memories/{id}` | Edit a personal context, preference, or goal; mark a goal completed |
| `DELETE /api/memories/{id}` | Remove a saved memory |

Declare static routes before `/{id}` routes. Validate filters, payload types, lengths, and IDs. Return safe errors rather than SQL/provider details. Use no-store responses.

A manually edited personal row can carry `data.manually_edited = true`; automatic extraction must preserve it unless you explicitly allow replacement. This avoids a later batch overwriting your correction without adding another column or table.

Memory deletion removes the row, not the original transcript. Do not reset evaluation checkpoints or automatically reprocess old conversations after deletion. A pending assessment or a future new statement can create a new matching memory; permanent suppression is not part of this simple version.

## 12. Files to add or change

Add:

- `backend/app/models/memory.py`: the single SQLAlchemy model.
- `backend/app/domain/memory.py`: small typed payloads and key normalization.
- `backend/app/services/memory_store.py`: inserts, personal upserts, grouping, listing, edits, and deletion.
- `backend/app/api/memory.py`: thin routes using the store.
- One Alembic migration and focused memory tests.

Change:

- `domain/performance.py` and `services/performance_evaluator.py`: expanded internal result, source metadata, and verification while preserving public snapshots.
- `prompts/evaluator.md`: assess the new batch and extract explicit personal context in the same call.
- `controllers/performance_tracker.py`: serialize batches and invoke atomic assessment/memory persistence.
- `services/session_persistence.py`: read the next unprocessed batch and atomically save assessment plus memory through the same DB session.
- `lib/llm/openrouter.py`, only if needed: reject token-limit completion so an incomplete assessment is not saved.
- The existing tutor context provider/`voice_turn.py`: include bounded relevant memory.
- `models/__init__.py` and `main.py`: register the model, store, and router.

Do not implement a second scheduler, create another LLM client for each assessment, or redesign the frontend for this feature.

## 13. Implementation order and checks

1. Add the table/model and typed payloads.
2. Add memory persistence, grouping, and API reads/edits.
3. Extend the existing evaluator request/result with source IDs and personal extraction.
4. Save assessment and memories atomically and update the tracker batch handling.
5. Add bounded memory context to tutor replies.
6. Verify with representative local conversations.

Required checks:

- Five learner messages trigger one evaluation; assistant messages do not count.
- Every returned valid mistake is saved, including different keys in the same message.
- Reprocessing the same source/key creates no duplicate; a new source with the same key adds a repeat.
- Explicit personal facts/goals persist across sessions; role-play and tutor statements do not become personal memory.
- Personal upserts and manual edits behave predictably.
- A failed save leaves both the previous performance snapshot and memory unchanged.
- Messages arriving during evaluation are assessed in the next batch without losing pending messages.
- Reopening a session recovers eligible unfinished batches.
- Source deletion keeps long-term memory; explicit memory deletion removes it.
- Existing performance UI, voice playback, settings, and vocabulary continue working.
- No pronunciation finding is stored in this version.

Future additions can include learner ownership, correct-attempt tracking, pronunciation assessment, and a durable worker if the project later needs them. They are not prerequisites for this implementation.
