import assert from 'node:assert/strict'
import { test } from 'node:test'
import { reportMarkdown } from '../src/features/progress/reportMarkdown.js'

const level = value => ({ value, code: 'B1', name: 'Intermediate', progress: Math.round((value - 3) * 100), next_code: 'B2' })
const skill = (key, label, value, score, change) => ({ key, label, cefr: value, level: level(value), score, change, note: `${label} assessment` })
const current = {
  id: 'current', status: 'completed',
  format_version: 1,
  period_start: '2026-10-15T00:00:00Z', period_end: '2026-10-22T00:00:00Z',
  completed_at: '2026-10-22T01:00:00Z', last_message_at: '2026-10-21T23:00:00Z',
  session_count: 24, learner_messages: 180, learner_words: 3200,
  level: level(3.28), measured_cefr: 3.27,
  skills: [skill('grammar', 'Grammar', 3.25, 53, -1), skill('fluency', 'Fluency', 3.12, 48, 0)],
  summary: 'You discussed technical topics clearly.', level_note: 'Frequent grammar errors reduce clarity.',
  strengths: [{ title: 'Precise vocabulary', example: 'I identified the bottleneck.' }],
  focus_areas: [{ title: 'Subject–verb agreement', example: 'He play football.', better: 'He plays football.' }],
  next_steps: ['NEXT_STEPS_MUST_NOT_BE_COPIED'],
  top_patterns: [{ pattern: 'subject_verb_agreement', label: 'Subject–verb agreement', count: 16 }],
  metrics: { learner_messages: 180, learner_words: 3200, words_per_message: 17.8, filler_rate: 0,
    vocabulary_variety: 0.81, practice_words_used: ['bottleneck', 'scalability'], practice_words_total: 10,
    corrections: 23, repeat_mistakes: 16 },
}

test('Markdown includes the entire current assessment and all metrics, excluding next steps', () => {
  const markdown = reportMarkdown(current)
  assert.ok(markdown.startsWith('# English performance report\n'))
  for (const text of [current.summary, current.level_note, '180', '3200', '24', '3.28', '3.27', '28% through', '72% to B2',
    'Grammar assessment', 'Fluency assessment', '53', '48', '−1', '±0', '17.8', '0.81', 'bottleneck, scalability',
    '23', '16', 'Subject–verb agreement', 'He play football.', 'He plays football.', 'I identified the bottleneck.']) {
    assert.ok(markdown.includes(text), `Missing ${text}`)
  }
  assert.match(markdown, /\| Fillers per 100 words \| 0 \|/)
  assert.match(markdown, /\| Total practice words \| 10 \|/)
  assert.ok(!markdown.includes('NEXT_STEPS_MUST_NOT_BE_COPIED'))
  assert.ok(!markdown.includes('## Next steps'))
})

test('history and CEFR changes are exported separately from score changes without duplicating the current report', () => {
  const previous = { ...current, id: 'previous', completed_at: '2026-10-20T01:00:00Z', level: level(3.25),
    skills: [skill('grammar', 'Grammar', 3.24, 54, 1)] }
  const markdown = reportMarkdown(current, [current, previous])
  assert.match(markdown, /\| Overall \| 3.25 \| 3.28 \| \+3 \|/)
  assert.match(markdown, /\| Grammar \| 3.24 \| 3.25 \| \+1 \|/)
  assert.match(markdown, /\| Fluency \| Not available \| 3.12 \| Not available \|/)
  const history = markdown.split('## Report history')[1]
  assert.equal(history.match(/2026-10-22T01:00:00.000Z/g).length, 1)
  assert.ok(history.indexOf('2026-10-20') < history.indexOf('2026-10-22'))
  assert.match(history, /\| 2026-10-20T01:00:00.000Z \| 3.25 \| 3.24 \| Not available \|/)
})

test('missing evidence, empty lists and new metric fields retain their meaning and Markdown stays readable', () => {
  const markdown = reportMarkdown({ ...current, level: null, measured_cefr: null,
    skills: [{ key: 'grammar', label: 'Grammar', score: null, cefr: null, level: null, change: null, note: 'a | b\nsecond line' }],
    summary: '# Heading [example]', strengths: [], focus_areas: [], top_patterns: [],
    metrics: { vocabulary_variety: null, practice_words_used: [], new_metric: { count: 0, samples: ['a', 'b'] } },
  })
  assert.match(markdown, /\| Vocabulary variety .* \| Not available \|/)
  assert.match(markdown, /\| Practice words used \| None \|/)
  assert.ok(markdown.includes('"count":0,"samples":\\["a","b"\\]'))
  assert.ok(markdown.includes('a \\| b<br>second line'))
  assert.ok(markdown.includes('\\# Heading \\[example\\]'))
  assert.equal(reportMarkdown(null), '')
  assert.equal(reportMarkdown({ ...current, status: 'running' }), '')
  assert.equal(reportMarkdown({ ...current, status: 'insufficient' }), '')
})

test('coaching exports assessment and verified evidence while excluding every practice instruction and target', () => {
  const markdown = reportMarkdown({ ...current, format_version: 2, level_note: 'OLD_LEVEL_NOTE_MUST_NOT_BE_COPIED',
    priorities: [{ title: 'Make agreement reliable', rationale: 'This affects everyday descriptions.',
      evidence: { key: 'pattern:subject_verb_agreement', label: 'Subject–verb agreement', detected_examples: 4,
        session_count: 3, seen_previously: true,
        examples: [{ session_id: 'a', quote: 'He play football.', better: 'He plays football.', note: 'Match the subject and verb.' }] },
      practice_steps: ['PRACTICE_STEPS_MUST_NOT_BE_COPIED'], minutes: 7,
      target: { attempts: 10, successes: 8, criterion: 'PRACTICE_GOAL_MUST_NOT_BE_COPIED' },
      next_check: 'TRANSFER_CHECK_MUST_NOT_BE_COPIED',
    }],
  })
  for (const text of [current.summary, 'Make agreement reliable', 'This affects everyday descriptions.',
    '4 distinct quoted examples across 3 conversations', 'Also detected in the previous report.',
    'He play football.', 'He plays football.', 'Match the subject and verb.']) {
    assert.ok(markdown.includes(text), `Missing ${text}`)
  }
  for (const text of ['OLD_LEVEL_NOTE', 'PRACTICE_STEPS', 'PRACTICE_GOAL', 'TRANSFER_CHECK', 'NEXT_STEPS', '## What went well']) {
    assert.ok(!markdown.includes(text), `Unexpected ${text}`)
  }
})

test('coaching without supported findings exports no invented priorities', () => {
  const markdown = reportMarkdown({ ...current, format_version: 2, priorities: [] })
  assert.ok(markdown.includes('No supported priority identified.'))
})
