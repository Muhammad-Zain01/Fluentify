import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
import vm from 'node:vm'
import {
  arrangeMistakes, categoryInfo, formatMemoryDate, groupMemories, isPast, localDay, memoryChanges, timesLabel,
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

async function loadModule(path, dependencies, context) {
  const module = new vm.SourceTextModule(await readFile(new URL(path, import.meta.url), 'utf8'), { context })
  await module.link(specifier => {
    const key = Object.keys(dependencies).find(name => specifier.includes(name))
    if (!key) throw new Error(`Unexpected import: ${specifier}`)
    return dependencies[key]
  })
  await module.evaluate()
  return module.namespace
}

test('the page loader keeps one list when the other fails and forwards cancellation', async () => {
  const context = vm.createContext({ URL })
  const signals = []
  const api = new vm.SyntheticModule(['listPersonalMemories', 'listMistakeGroups'], function () {
    this.setExport('listPersonalMemories', async options => { signals.push(options.signal); return { items: [], total: 0 } })
    this.setExport('listMistakeGroups', async options => { signals.push(options.signal); throw new Error('Learning memory is unavailable.') })
  }, { context })
  const { memoryLoader, shouldRevalidateMemory } = await loadModule('../src/features/memory/loaders.js', { api }, context)
  const request = new Request('http://localhost/personal')
  const data = await memoryLoader({ request })
  // Objects from the sandbox have its prototypes; compare their JSON.
  assert.equal(JSON.stringify(data.personal), JSON.stringify({ page: { items: [], total: 0 }, error: null }))
  assert.equal(JSON.stringify(data.mistakes), JSON.stringify({ page: null, error: 'Learning memory is unavailable.' }))
  assert.deepEqual(signals, [request.signal, request.signal])
  const reload = (current, next) => shouldRevalidateMemory({
    currentUrl: new URL(current, 'http://localhost'), nextUrl: new URL(next, 'http://localhost'), defaultShouldRevalidate: true,
  })
  assert.equal(reload('/personal', '/personal?tab=mistakes'), false)
  assert.equal(reload('/personal?tab=mistakes', '/personal'), false)
  assert.equal(reload('/personal', '/personal'), true, 'revalidate() after an edit or delete still reloads')
  assert.equal(reload('/dashboard', '/personal?tab=mistakes'), true)
})
