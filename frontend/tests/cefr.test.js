import assert from 'node:assert/strict'
import { test } from 'node:test'
import { CEFR_LEVELS, cefrLevel, overallScore, smoothedScore } from '../src/features/personal/cefr.js'

test('the overall score averages the skills that were assessed', () => {
  assert.equal(overallScore({ grammar: 60, vocabulary: 50, fluency: 70 }), 60)
  assert.equal(overallScore({ grammar: 60, vocabulary: null, fluency: 40 }), 50)
  assert.equal(overallScore({ grammar: null }), null)
  assert.equal(overallScore(undefined), null)
})

test('recent assessments are averaged so one session does not move the level', () => {
  const history = [{ grammar: 10 }, { grammar: 60 }, { grammar: 70 }]
  assert.equal(smoothedScore(history, 2), 65)
  assert.equal(smoothedScore([{ grammar: null }]), null)
  assert.equal(smoothedScore([]), null)
})

test('a score maps to its level, progress through it and points to the next', () => {
  assert.deepEqual(
    (({ code, progress, pointsToNext, next }) => ({ code, progress, pointsToNext, next: next.code }))(cefrLevel(62.5)),
    { code: 'B2', progress: 63, pointsToNext: 8, next: 'C1' },
  )
  assert.equal(cefrLevel(0).code, 'A1')
  assert.equal(cefrLevel(20).code, 'A2')
  assert.equal(cefrLevel(19.9).code, 'A1')
  assert.equal(cefrLevel(35).progress, 0)
  const top = cefrLevel(120)
  assert.deepEqual([top.code, top.next, top.pointsToNext, top.score], ['C2', null, 0, 100])
  assert.equal(cefrLevel(-5).code, 'A1')
  assert.equal(cefrLevel(null), null)
  assert.deepEqual(CEFR_LEVELS.map(level => level.code), ['A1', 'A2', 'B1', 'B2', 'C1', 'C2'])
})
