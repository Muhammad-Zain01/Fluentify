import assert from 'node:assert/strict'
import { test } from 'node:test'
import * as lessons from '../src/features/lessons/presentation.js'
import { addCardPart, validateCard, validateParts } from '../src/features/voice/replyParts.js'

const status = overrides => ({ attempts: 0, completed: 0, best: 0, open: null, recent: [], review: null, ...overrides })

test('the lesson action continues, reviews, practises again or starts', () => {
  assert.equal(lessons.lessonAction(status({ open: { percent: 40, session_id: 's1' } })), 'Continue')
  assert.equal(lessons.lessonAction(status({ completed: 1, review: { due: true } })), 'Review now')
  assert.equal(lessons.lessonAction(status({ completed: 1, review: { due: false } })), 'Practise again')
  assert.equal(lessons.lessonAction(status()), 'Start lesson')
  assert.deepEqual(lessons.startChoice(status({ open: { percent: 10, session_id: 's1' } })), { resume: 's1' })
  assert.deepEqual(lessons.startChoice(status({ open: { percent: 0, session_id: 's1' } })), { kind: 'lesson' })
  assert.deepEqual(lessons.startChoice(status({ review: { due: true } })), { kind: 'review' })
})

test('lessons filter by family and search, and summarise progress', () => {
  const items = [
    { id: 'a', family: 'fix', title: 'Past simple', goal: 'Tell stories', custom: false, status: status({ completed: 1, review: { mastered: true } }) },
    { id: 'b', family: 'grow', title: 'Whereas', goal: 'Contrast ideas', custom: true, status: status({ open: { percent: 30 } }) },
    { id: 'c', family: 'roleplay', title: 'At a café', goal: 'Order food', custom: false, status: status() },
  ]
  assert.deepEqual(lessons.filterLessons(items, { family: 'grow' }).map(item => item.id), ['b'])
  assert.deepEqual(lessons.filterLessons(items, { query: 'STORIES' }).map(item => item.id), ['a'])
  assert.deepEqual(lessons.summarizeLessons(items), { completed: 1, inProgress: 1, mastered: 1, custom: 1 })
  assert.equal(lessons.familyInfo('style').label, 'Conversation styles')
  assert.equal(lessons.familyInfo('unknown').label, 'Lesson')
})

test('curriculum filters find target vocabulary and preserve sequence without mutating input', () => {
  const items = [
    { id: 'advanced', family: 'grow', title: 'Investigate', goal: 'Explain a problem', level: 'C1', track: 'phrasal_verbs', sequence: 20, expressions: ['rule out', 'look into'] },
    { id: 'foundation', family: 'fix', title: 'Past tense', goal: 'Tell a story', level: 'A2' },
    { id: 'intro', family: 'grow', title: 'Assess a proposal', goal: 'Make a choice', level: 'B2', track: 'vocabulary', sequence: 10, expressions: ['feasible'] },
  ]
  assert.deepEqual(lessons.filterLessons(items, { track: 'phrasal_verbs', level: 'C1' }).map(item => item.id), ['advanced'])
  assert.deepEqual(lessons.filterLessons(items, { query: 'RULE OUT' }).map(item => item.id), ['advanced'])
  assert.deepEqual(lessons.filterLessons(items).map(item => item.id), ['intro', 'advanced', 'foundation'])
  assert.deepEqual(items.map(item => item.id), ['advanced', 'foundation', 'intro'])
  assert.equal(lessons.filterLessons(items, { level: 'B2', track: 'phrasal_verbs' }).length, 0)
})

test('independent tasks hide vocabulary notes until teaching or debrief resumes', () => {
  const state = key => ({ complete: false, phase: { key } })
  const grow = { family: 'grow', success: { independent_distinct: 3 } }
  const roleplay = { family: 'roleplay', success: { independent_distinct: 3 } }
  const style = { family: 'style', success: { independent_distinct: 3 } }
  assert.equal(lessons.unhelpedLessonTask(state('check'), grow), true)
  assert.equal(lessons.unhelpedLessonTask(state('roleplay'), roleplay), true)
  assert.equal(lessons.unhelpedLessonTask(state('guided'), grow), false)
  assert.equal(lessons.unhelpedLessonTask(state('debrief'), roleplay), false)
  assert.equal(lessons.unhelpedLessonTask({ ...state('check'), complete: true }, grow), false)
  // Style's mini role-play is coached, and lessons without an independent goal keep showing their phrases.
  assert.equal(lessons.unhelpedLessonTask(state('roleplay'), style), false)
  assert.equal(lessons.unhelpedLessonTask(state('check'), { family: 'grow', success: { independent_distinct: 0 } }), false)
  assert.equal(lessons.unhelpedLessonTask(state('roleplay'), { family: 'roleplay', success: {} }), false)
})

test('timing, review labels and the plan day for today', () => {
  assert.deepEqual(lessons.lessonTiming(10, 150), { estimate: 600, percent: 25, remainingMinutes: 8, over: false })
  assert.equal(lessons.lessonTiming(10, 700).over, true)
  assert.equal(lessons.lessonTiming(10, 700).percent, 100)
  assert.equal(lessons.reviewLabel({ mastered: true }), 'Mastered')
  assert.equal(lessons.reviewLabel({ due: true }), 'Review due')
  assert.equal(lessons.reviewLabel(null), null)
  assert.equal(lessons.localToday(new Date(2026, 0, 5)), '2026-01-05')
  const schedule = Array.from({ length: 30 }, (_, index) => ({ day: index + 1, slots: [] }))
  assert.equal(lessons.planToday({ today: 3, days: 30, schedule }).day, 3)
  assert.equal(lessons.planToday({ today: -2, days: 30, schedule }).day, 1, 'a plan that starts later shows its first day')
  assert.equal(lessons.planToday({ today: 40, days: 30, schedule }).day, 30)
  assert.equal(lessons.slotLabel({ kind: 'review', review_stage: 2 }), 'Review 2')
  assert.equal(lessons.slotLabel({ kind: 'new' }), 'New')
})

test('clue cards keep the learner sentence and give the answer only at the last level', () => {
  const clue = data => ({ type: 'clue', data: { sentence: 'My brother go to work', ...data } })
  assert.deepEqual(validateCard(clue({ level: 1 })), clue({ level: 1 }))
  assert.deepEqual(validateCard(clue({ level: 3, choices: [' go', 'goes '] })).data.choices, ['go', 'goes'])
  assert.equal(validateCard(clue({ level: 2, answer: 'My brother goes to work' })), null)
  assert.ok(validateCard(clue({ level: 4, answer: 'My brother goes to work', pattern: 'subject_verb_agreement' })))
  for (const bad of [{ level: 0 }, { level: 5 }, { level: 1.5 }, { level: 2, choices: ['only one'] }, { level: 1, extra: 'x' }]) {
    assert.equal(validateCard(clue(bad)), null, JSON.stringify(bad))
  }
  const parts = validateParts([{ type: 'text', data: { text: 'Almost!' } }, clue({ level: 2, hint: 'Look at the verb.' })])
  assert.equal(parts[1].data.hint, 'Look at the verb.')
  assert.equal(addCardPart([], 0, clue({ level: 1 }))[0].type, 'clue')
})
