import assert from 'node:assert/strict'
import { test } from 'node:test'
import { lessonPreview, phraseMatches } from '../src/features/sessions/lessonPreview.js'

test('reference content is isolated from real phrase-use counts', () => {
  assert.equal(lessonPreview.messages.length, 5)
  assert.equal(lessonPreview.vocabulary.length, 5)
  assert.deepEqual(phraseMatches([]), [false, false, false, false, false])
  assert.deepEqual(phraseMatches([{ role: 'assistant', text: 'as discussed, follow up, on the same page, touch base, keep me posted' }]), [false, false, false, false, false])
})

test('phrase indicators only match complete phrases in learner text', () => {
  assert.deepEqual(phraseMatches([{ role: 'user', text: 'AS DISCUSSED, I will follow   up. We are on the same page.' }]), [true, true, true, false, false])
  assert.deepEqual(phraseMatches([{ role: 'user', text: 'misfollow up and touch bases' }]), [false, false, false, false, false])
})
