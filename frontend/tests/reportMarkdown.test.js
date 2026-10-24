import assert from 'node:assert/strict'
import { test } from 'node:test'
import { reportMarkdown } from '../src/features/progress/reportMarkdown.js'

const level = value => ({ value, code: 'B1', name: 'Intermediate', progress: Math.round((value - 3) * 100), next_code: 'B2' })
const skill = (key, label, value, score, change) => ({ key, label, cefr: value, level: level(value), score, change, note: `${label} assessment` })
const current = {
  id: 'current', status: 'completed',
  period_start: '2026-10-15T00:00:00Z', period_end: '2026-10-22T00:00:00Z',
  completed_at: '2026-10-22T01:00:00Z', last_message_at: '2026-10-21T23:00:00Z',
  session_count: 24, learner_messages: 180, learner_words: 3200,
  level: level(3.28), measured_cefr: 3.27,
  skills: [skill('grammar', 'Grammar', 3.25, 53, -1), skill('fluency', 'Fluency', 3.12, 48, 0)],
  summary: 'You discussed technical topics clearly.',
  skill_plan: [
    { skill: 'grammar', role: 'focus', time_share: 65, action: 'Practise verbs that match their subject.' },
    { skill: 'fluency', role: 'strength', time_share: 35, action: 'Keep answering at length.' },
  ],
  strengths: [{ skill: 'fluency', title: 'Long, complete answers', detail: 'You keep talking without stopping.',
    quotes: [{ session_id: 'b', quote: 'I identified the bottleneck.', note: 'Precise.' }] }],
  focus_areas: [{ skill: 'grammar', title: 'Make verbs match their subjects', why: 'Listeners follow who did what.',
    practice: ['Describe a teammate in five sentences.', 'Check every verb after he or she.'],
    evidence: [{ key: 'pattern:subject_verb_agreement', label: 'Subject–verb agreement', kind: 'mistake_pattern', skill: 'grammar',
      detected_examples: 4, session_count: 3, seen_previously: true,
      examples: [{ session_id: 'a', quote: 'He play football.', better: 'He plays football.', note: 'Match the subject and verb.' }] }] }],
  top_patterns: [{ pattern: 'subject_verb_agreement', label: 'Subject–verb agreement', count: 16 }],
  metrics: { learner_messages: 180, learner_words: 3200, words_per_message: 17.8, filler_rate: 0,
    vocabulary_variety: 0.81, practice_words_used: ['bottleneck', 'scalability'], practice_words_total: 10,
    corrections: 23, repeat_mistakes: 16 },
}

test('Markdown includes the assessment, study plan, evidence and all metrics', () => {
  const markdown = reportMarkdown(current)
  assert.ok(markdown.startsWith('# English performance report\n'))
  for (const text of [current.summary, '180', '3200', '24', '3.28', '3.27', '28% through', '72% to B2',
    'Grammar assessment', 'Fluency assessment', '53', '48', '−1', '±0', '17.8', '0.81', 'bottleneck, scalability',
    '23', '16', 'Subject–verb agreement', 'He play football.', 'He plays football.', 'I identified the bottleneck.']) {
    assert.ok(markdown.includes(text), `Missing ${text}`)
  }
  assert.match(markdown, /\| Fillers per 100 words \| 0 \|/)
  assert.match(markdown, /\| Total practice words \| 10 \|/)
  assert.match(markdown, /\| Grammar \| Focus \| 65% \| Practise verbs that match their subject\. \|/)
  assert.match(markdown, /\| Fluency \| Strength \| 35% \| Keep answering at length\. \|/)
  for (const text of ['### 1. Make verbs match their subjects', '- Describe a teammate in five sentences.',
    '4 distinct quoted examples across 3 conversations. Also in the previous report.', 'Long, complete answers']) {
    assert.ok(markdown.includes(text), `Missing ${text}`)
  }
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

test('a report without a plan or findings exports no invented advice', () => {
  const markdown = reportMarkdown({ ...current, skill_plan: [], strengths: [], focus_areas: [] })
  assert.ok(markdown.includes('## Study plan\n\nNot available.'))
  assert.ok(markdown.includes('No supported focus area identified.'))
})
