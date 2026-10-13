import assert from 'node:assert/strict'
import { test } from 'node:test'
import { DEFAULT_CADENCE, learnerMessageCount, performanceCadence, metricChange, metricScore, mistakesFor, performanceMetrics } from '../src/features/sessions/performance.js'

const snapshot = (scores, mistakes = []) => ({ scores, mistakes, summary: '', evaluated_through: 10, created_at: '2026-10-13T12:00:00Z' })

test('score changes are derived in points from current and previous snapshots', () => {
  const performance = {
    current: snapshot({ grammar: 62, vocabulary: 55, fluency: 48 }),
    previous: snapshot({ grammar: 70, vocabulary: 52, fluency: 48 }),
  }
  assert.deepEqual(metricChange(performance, 'grammar'), { delta: -8, direction: 'down' })
  assert.deepEqual(metricChange(performance, 'vocabulary'), { delta: 3, direction: 'up' })
  assert.deepEqual(metricChange(performance, 'fluency'), { delta: 0, direction: 'same' })
})

test('no change is shown without a previous snapshot or when either score is null', () => {
  assert.equal(metricChange({ current: snapshot({ grammar: 60 }), previous: null }, 'grammar'), null)
  assert.equal(metricChange({ current: snapshot({ grammar: null }), previous: snapshot({ grammar: 50 }) }, 'grammar'), null)
  assert.equal(metricChange({ current: snapshot({ grammar: 50 }), previous: snapshot({ grammar: null }) }, 'grammar'), null)
  assert.equal(metricChange(null, 'grammar'), null)
  assert.equal(metricScore({ current: snapshot({ grammar: null }) }, 'grammar'), null)
  assert.equal(metricScore({ current: snapshot({ grammar: 0 }) }, 'grammar'), 0)
})

test('mistakes are grouped by metric and learner messages are counted', () => {
  const performance = { current: snapshot({}, [
    { category: 'grammar', said: 'I go', better: 'I went', why: 'Past tense.' },
    { category: 'fluency', said: 'and and', better: 'and', why: 'Repetition.' },
  ]) }
  assert.deepEqual(mistakesFor(performance, 'grammar').map(item => item.said), ['I go'])
  assert.deepEqual(mistakesFor(null, 'grammar'), [])
  assert.equal(learnerMessageCount([{ role: 'user' }, { role: 'assistant' }, { role: 'user' }]), 2)
  assert.deepEqual(performanceMetrics.map(metric => metric.key), ['grammar', 'vocabulary', 'fluency'])
})

test('cadence comes from the backend with safe fallbacks', () => {
  assert.deepEqual(performanceCadence({ every: 3, window: 12 }), { every: 3, window: 12 })
  assert.deepEqual(performanceCadence(null), DEFAULT_CADENCE)
  assert.deepEqual(performanceCadence({ every: 0, window: 'x' }), DEFAULT_CADENCE)
})
