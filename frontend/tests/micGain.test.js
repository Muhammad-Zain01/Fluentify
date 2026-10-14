import assert from 'node:assert/strict'
import test from 'node:test'
import { levelAdvice, meterPercent } from '../src/features/voice/micGain.js'

test('meter maps loudness onto a -60..0 dBFS scale', () => {
  assert.equal(meterPercent(0), 0)
  assert.equal(meterPercent(1), 100)
  assert.equal(Math.round(meterPercent(0.1)), 67)
  assert.equal(meterPercent(0.0001), 0)
})

test('level advice tells the learner whether to add or reduce gain', () => {
  assert.equal(levelAdvice(0).key, 'idle')
  assert.equal(levelAdvice(0.05).key, 'quiet')
  assert.equal(levelAdvice(0.4).key, 'good')
  assert.equal(levelAdvice(0.97).key, 'loud')
})
