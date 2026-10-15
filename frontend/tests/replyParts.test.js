import assert from 'node:assert/strict'
import { test } from 'node:test'
import { addCardPart, addTextPart, diffWords, hasCards, validateCard, validateParts, visibleParts } from '../src/features/voice/replyParts.js'

export const EXAMPLES = {
  correction: { items: [{ original: 'Yesterday I go to work.', corrected: 'Yesterday I went to work.', reason: 'Use the past tense for a completed action.' }] },
  alternative: { original: 'I want some help.', alternative: 'Could you help me, please?', explanation: 'Both are acceptable. The second is a more polite request.' },
  vocabulary: { expression: 'figure out', meaning: 'Understand something or find a solution.', example: 'I need to figure out why the microphone stopped working.' },
  grammar: { rule: "Use a plural noun after 'one of'.", pattern: 'one of + plural noun', example: 'This is one of the most important tasks.' },
  pronunciation: { word: 'important', pronunciation: 'im-POR-tuhnt', tip: 'Stress the second syllable.' },
  practice: { instruction: 'Describe one thing you did yesterday using the past tense.', hint: 'You can start with: Yesterday I...' },
}
const correction = { type: 'correction', data: EXAMPLES.correction }

test('each of the six example cards validates unchanged', () => {
  for (const [type, data] of Object.entries(EXAMPLES)) assert.deepEqual(validateCard({ type, data }), { type, data })
  assert.deepEqual(validateCard({ type: 'practice', data: { instruction: '  Try it.  ' } }), { type: 'practice', data: { instruction: 'Try it.' } })
})

test('correction items keep their mistake pattern so stored cards stay valid', () => {
  const fix = { original: 'he go', corrected: 'he goes', reason: 'Add -s after he.', pattern: 'subject_verb_agreement' }
  assert.deepEqual(validateCard({ type: 'correction', data: { items: [fix] } }).data.items[0], fix)
  assert.equal(validateCard({ type: 'correction', data: { items: [{ ...fix, pattern: '' }] } }), null)
  assert.equal(validateCard({ type: 'correction', data: { items: [{ ...fix, pattern: 'x'.repeat(61) }] } }), null)
})

test('a correction lists up to four fixes and descriptions are optional', () => {
  const items = [{ original: 'I go yesterday', corrected: 'I went yesterday' }, { original: 'friction to join', corrected: 'trouble joining', reason: ' have trouble + -ing ' }]
  assert.deepEqual(validateCard({ type: 'correction', data: { items } }).data.items[1].reason, 'have trouble + -ing')
  const many = Array.from({ length: 5 }, (_, n) => ({ original: `a ${n}`, corrected: `b ${n}` }))
  assert.equal(validateCard({ type: 'correction', data: { items: many } }), null)
  assert.equal(validateCard({ type: 'correction', data: { items: [] } }), null)
  assert.equal(validateCard({ type: 'correction', data: { original: 'a', corrected: 'b' } }), null)
  assert.equal(validateCard({ type: 'correction', data: { items: [{ original: 'a', corrected: 'b', html: 'x' }] } }), null)
  assert.deepEqual(validateCard({ type: 'vocabulary', data: { expression: 'x', meaning: 'y' } }), { type: 'vocabulary', data: { expression: 'x', meaning: 'y' } })
  assert.equal(validateCard({ type: 'vocabulary', data: { expression: 'x' } }), null)
})

test('invalid or unknown cards are ignored', () => {
  const bad = [
    { type: 'correction', version: 1, data: EXAMPLES.correction },
    { type: 'correction', data: { ...EXAMPLES.correction, html: '<b>x</b>' } },
    { type: 'quiz', data: {} },
    { type: 'text', data: { text: 'Hello' } },
    { type: 'constructor', data: {} },
    { type: 'grammar', data: { rule: 'A rule.', example: 'An example.' } },
    { type: 'vocabulary', data: { ...EXAMPLES.vocabulary, meaning: '   ' } },
    { type: 'pronunciation', data: { ...EXAMPLES.pronunciation, word: 7 } },
    { type: 'practice', data: { instruction: 'Try it.', hint: null } },
    { type: 'vocabulary', data: { ...EXAMPLES.vocabulary, expression: 'x'.repeat(101) } },
    null, 'correction', ['correction'],
  ]
  for (const card of bad) assert.equal(validateCard(card), null, JSON.stringify(card))
})

test('stored parts validate as a whole and fall back to text when incompatible', () => {
  const parts = [{ type: 'text', data: { text: 'Hi.' } }, correction]
  assert.deepEqual(validateParts(parts), parts)
  assert.equal(validateParts([...parts, { type: 'quiz', data: {} }]), null)
  assert.equal(validateParts([correction, correction, correction]), null)
  assert.equal(validateParts(null), null)
  assert.equal(hasCards(parts), true)
  assert.equal(hasCards([{ type: 'text', data: { text: 'Hi.' } }]), false)
})

test('streamed parts keep backend order and ignore duplicate cards', () => {
  let parts = []
  parts = addTextPart(parts, 0, 'Use the past ')
  parts = addTextPart(parts, 0, 'tense.\n\n')
  parts = addCardPart(parts, 1, correction)
  parts = addCardPart(parts, 1, { type: 'practice', data: { instruction: 'Duplicate index.' } })
  parts = addTextPart(parts, 1, 'cannot overwrite a card')
  parts = addTextPart(parts, 2, 'Try again?')
  parts = addCardPart(parts, 3, { type: 'quiz', data: {} })
  assert.deepEqual(parts, [{ type: 'text', data: { text: 'Use the past tense.\n\n' } }, correction, { type: 'text', data: { text: 'Try again?' } }])
  // Older servers without part indexes keep appending to the current text part.
  assert.deepEqual(addTextPart(addTextPart([], undefined, 'Hello '), undefined, 'there.'), [{ type: 'text', data: { text: 'Hello there.' } }])
  assert.deepEqual(addTextPart([correction], undefined, 'After.'), [correction, { type: 'text', data: { text: 'After.' } }])
})

test('a reply never shows more than two cards and skips holes', () => {
  let parts = [correction]
  parts = addCardPart(parts, 1, { type: 'practice', data: { instruction: 'One.' } })
  parts = addCardPart(parts, 2, { type: 'practice', data: { instruction: 'Two.' } })
  assert.equal(parts.length, 2)
  const sparse = addCardPart([], 2, correction)
  assert.deepEqual(visibleParts([...sparse, { type: 'text', data: { text: '  ' } }]), [correction])
})

test('adjacent changed words form one highlighted phrase', () => {
  const { before, after } = diffWords('if it has any friction to join that meeting', 'if it has any trouble joining the meeting')
  assert.deepEqual(before.filter(part => part.changed).map(part => part.text), ['friction to join that'])
  assert.deepEqual(after.filter(part => part.changed).map(part => part.text), ['trouble joining the'])
})

test('correction diff marks only the changed words', () => {
  const { before, after } = diffWords('Yesterday I go to work.', 'Yesterday I went to work.')
  assert.deepEqual(before.filter(part => part.changed).map(part => part.text), ['go'])
  assert.deepEqual(after.filter(part => part.changed).map(part => part.text), ['went'])
  assert.equal(before.map(part => part.text).join(''), 'Yesterday I go to work.')
  assert.equal(after.map(part => part.text).join(''), 'Yesterday I went to work.')
  const added = diffWords('I like it.', 'I really like it.')
  assert.deepEqual(added.before.filter(part => part.changed), [])
  assert.deepEqual(added.after.filter(part => part.changed).map(part => part.text.trim()), ['really'])
})
