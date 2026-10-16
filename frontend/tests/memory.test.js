import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
import vm from 'node:vm'
import {
  arrangeMistakes, categoryInfo, filterMemories, formatMemoryDate, groupMemories, isPast, localDay, memoryChanges, memoryStats, timesLabel,
} from '../src/features/memory/presentation.js'

const memory = (fields = {}) => ({
  id: crypto.randomUUID(), kind: 'fact', label: 'Profession', value: 'Nurse', status: 'active', event_date: null,
  last_confirmed_at: '2026-10-10T09:00:00+00:00', ...fields,
})

const group = (fields = {}) => ({
  id: crypto.randomUUID(), category: 'grammar', label: 'Articles', occurrence_count: 1,
  last_seen_at: '2026-10-10T09:00:00+00:00', ...fields,
})

test('memories are grouped by section, newest first, with upcoming events before past ones', () => {
  const today = new Date(2026, 9, 15)
  const items = [
    memory({ label: 'Old fact', last_confirmed_at: '2026-10-01T09:00:00+00:00' }),
    memory({ label: 'New fact', last_confirmed_at: '2026-10-14T09:00:00+00:00' }),
    memory({ kind: 'goal', label: 'Interviews' }),
    memory({ kind: 'event', label: 'Past trip', event_date: '2026-10-01' }),
    memory({ kind: 'event', label: 'Undated' }),
    memory({ kind: 'event', label: 'Interview', event_date: '2026-10-20' }),
    memory({ kind: 'event', label: 'Exam', event_date: '2026-10-16' }),
  ]
  const sections = Object.fromEntries(groupMemories(items, today).map(section => [section.kind, section.items.map(item => item.label)]))
  assert.deepEqual(sections, {
    fact: ['New fact', 'Old fact'],
    goal: ['Interviews'],
    preference: [],
    event: ['Exam', 'Interview', 'Undated', 'Past trip'],
  })
})

test('an event is past after its date or when marked past', () => {
  assert.equal(isPast(memory({ kind: 'event', event_date: '2026-10-14' }), '2026-10-15'), true)
  assert.equal(isPast(memory({ kind: 'event', event_date: '2026-10-15' }), '2026-10-15'), false)
  assert.equal(isPast(memory({ kind: 'event' }), '2026-10-15'), false)
  assert.equal(isPast(memory({ status: 'past' }), '2026-10-15'), true)
  assert.equal(isPast(memory({ event_date: '2026-01-01' }), '2026-10-15'), false, 'only events expire')
  assert.equal(localDay(new Date(2026, 0, 5, 23, 59)), '2026-01-05')
})

test('mistake groups filter by category and sort by count or recency', () => {
  const groups = [
    group({ label: 'Articles', occurrence_count: 2, last_seen_at: '2026-10-14T00:00:00+00:00' }),
    group({ label: 'Tense', occurrence_count: 9, last_seen_at: '2026-10-01T00:00:00+00:00' }),
    group({ label: 'Word choice', category: 'vocabulary', occurrence_count: 2, last_seen_at: '2026-10-15T00:00:00+00:00' }),
  ]
  const labels = list => list.map(item => item.label)
  assert.deepEqual(labels(arrangeMistakes(groups)), ['Tense', 'Word choice', 'Articles'])
  assert.deepEqual(labels(arrangeMistakes(groups, { sort: 'recent' })), ['Word choice', 'Articles', 'Tense'])
  assert.deepEqual(labels(arrangeMistakes(groups, { category: 'grammar' })), ['Tense', 'Articles'])
  assert.equal(groups[0].label, 'Articles', 'the loaded list is not reordered in place')
})

test('labels describe counts, categories and dates', () => {
  assert.equal(timesLabel(1), 'Once')
  assert.equal(timesLabel(12), '12 times')
  assert.equal(categoryInfo('vocabulary').label, 'Vocabulary')
  assert.equal(categoryInfo('unknown').tone, 'neutral')
  assert.equal(formatMemoryDate(null), '')
  assert.equal(formatMemoryDate('not a date'), '')
  assert.match(formatMemoryDate('2026-10-20'), /20/)
  assert.match(formatMemoryDate('2026-10-20T10:00:00+00:00'), /2026/)
})

test('an edit sends only the fields that changed', () => {
  const item = memory({ kind: 'event', event_date: '2026-10-20' })
  assert.deepEqual(memoryChanges(item, { label: ' Profession ', value: 'Nurse', status: 'active', event_date: '2026-10-20' }), {})
  assert.deepEqual(memoryChanges(item, { label: 'Job', value: ' Head nurse ', status: 'past', event_date: '' }),
    { label: 'Job', value: 'Head nurse', status: 'past', event_date: null })
  assert.deepEqual(memoryChanges(memory(), { label: 'Profession', value: 'Nurse' }), {})
})

test('memories filter by kind and by text in their name, content or quote', () => {
  const items = [
    memory({ label: 'Profession', value: 'Nurse', evidence: 'I work nights at the hospital' }),
    memory({ kind: 'goal', label: 'Interviews', value: 'Prepare for job interviews' }),
  ]
  const labels = options => filterMemories(items, options).map(item => item.label)
  assert.deepEqual(labels({}), ['Profession', 'Interviews'])
  assert.deepEqual(labels({ kind: 'goal' }), ['Interviews'])
  assert.deepEqual(labels({ query: '  HOSPITAL ' }), ['Profession'])
  assert.deepEqual(labels({ kind: 'goal', query: 'nurse' }), [])
})

test('memory stats count both kinds of memory, split them, and find what is new', () => {
  const now = new Date('2026-10-16T12:00:00Z')
  const memories = [
    memory({ created_at: '2026-10-15T09:00:00+00:00', last_confirmed_at: '2026-10-15T09:00:00+00:00' }),
    memory({ kind: 'goal', created_at: '2026-09-01T09:00:00+00:00' }),
  ]
  const groups = [
    group({ occurrence_count: 4, first_seen_at: '2026-09-01T09:00:00+00:00', last_seen_at: '2026-10-16T08:00:00+00:00' }),
    group({ category: 'vocabulary', occurrence_count: 2, first_seen_at: '2026-10-12T09:00:00+00:00' }),
  ]
  const stats = memoryStats(memories, groups, now)
  assert.equal(stats.total, 4)
  assert.equal(stats.personal, 2)
  assert.equal(stats.mistakes, 2)
  assert.equal(stats.occurrences, 6)
  assert.equal(stats.newThisWeek, 2)
  assert.equal(stats.lastUpdated, '2026-10-16T08:00:00+00:00')
  assert.deepEqual(stats.kinds.map(kind => [kind.key, kind.count]), [['fact', 1], ['goal', 1], ['preference', 0], ['event', 0]])
  assert.deepEqual(stats.categories.map(category => [category.key, category.count, category.occurrences]),
    [['grammar', 1, 4], ['vocabulary', 1, 2], ['fluency', 0, 0]])
  assert.equal(memoryStats([], []).lastUpdated, null)
})

test('the Memory loader keeps one list when the other fails; switching tabs does not reload', async () => {
  const context = vm.createContext({ URL })
  const signals = []
  const api = new vm.SyntheticModule(['listPersonalMemories', 'listMistakeGroups'], function () {
    this.setExport('listPersonalMemories', async options => { signals.push(options.signal); return { items: [], total: 0 } })
    this.setExport('listMistakeGroups', async options => { signals.push(options.signal); throw new Error('Learning memory is unavailable.') })
  }, { context })
  const module = new vm.SourceTextModule(await readFile(new URL('../src/features/memory/loaders.js', import.meta.url), 'utf8'), { context })
  await module.link(() => api)
  await module.evaluate()
  const loaders = module.namespace
  const request = new Request('http://localhost/memory')
  const data = await loaders.memoryLoader({ request })
  // Objects from the sandbox have its prototypes; compare their JSON.
  assert.equal(JSON.stringify(data), JSON.stringify({
    personal: { page: { items: [], total: 0 }, error: null },
    mistakes: { page: null, error: 'Learning memory is unavailable.' },
  }))
  assert.ok(signals.length === 2 && signals.every(signal => signal === request.signal))
  const reload = (current, next) => loaders.shouldRevalidateMemory({
    currentUrl: new URL(current, 'http://localhost'), nextUrl: new URL(next, 'http://localhost'), defaultShouldRevalidate: true,
  })
  assert.equal(reload('/memory', '/memory?tab=mistakes'), false)
  assert.equal(reload('/memory', '/memory'), true, 'revalidate() after an edit or forget still reloads')
  assert.equal(reload('/dashboard', '/memory?tab=mistakes'), true)
})
