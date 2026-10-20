import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
import vm from 'node:vm'
import {
  activityRows,
  durationLabel,
  greeting,
  levelTrend,
  practiceMix,
  toMinutes,
  trend,
} from '../src/features/dashboard/presentation.js'

const sandbox = { fetch: null, Response, AbortController, URLSearchParams, Intl }
const apiClient = await loadSource('../src/lib/apiClient.js', () => { throw new Error('apiClient has no imports') })
const dashboard = await loadSource('../src/features/dashboard/api.js', specifier => {
  if (specifier.includes('apiClient')) return apiClient
  throw new Error(`Unknown import: ${specifier}`)
})

async function loadSource(path, link) {
  const module = new vm.SourceTextModule(await readFile(new URL(path, import.meta.url), 'utf8'), {
    context: vm.createContext(sandbox),
    initializeImportMeta: meta => { meta.env = { VITE_API_URL: 'http://localhost:8000' } },
  })
  await module.link(link)
  await module.evaluate()
  return module
}

test('dashboard API sends the time zone and weeks in one request', async () => {
  let request
  sandbox.fetch = async (url, options) => {
    request = { url, options }
    return new Response(JSON.stringify({ learner: { name: 'Zain' } }), { status: 200 })
  }
  const controller = new AbortController()
  assert.deepEqual(await dashboard.namespace.getDashboard({ weeks: 4, timeZone: 'Asia/Karachi' }, { signal: controller.signal }), { learner: { name: 'Zain' } })
  assert.equal(request.url, 'http://localhost:8000/api/dashboard?tz=Asia%2FKarachi&weeks=4')
  assert.equal(request.options.signal, controller.signal)
})

test('dashboard API defaults to the browser time zone', async () => {
  let url
  sandbox.fetch = async value => {
    url = new URL(value)
    return new Response('{}', { status: 200 })
  }
  await dashboard.namespace.getDashboard()
  assert.equal(url.searchParams.get('tz'), Intl.DateTimeFormat().resolvedOptions().timeZone)
  assert.equal(url.searchParams.get('weeks'), '8')
})

test('dashboard API preserves backend errors', async () => {
  sandbox.fetch = async () => new Response(JSON.stringify({ detail: 'Your dashboard is unavailable right now.' }), { status: 503 })
  await assert.rejects(dashboard.namespace.getDashboard(), error => {
    assert.equal(error.status, 503)
    assert.equal(error.message, 'Your dashboard is unavailable right now.')
    return true
  })
})

test('durations read as minutes and hours', () => {
  assert.equal(toMinutes(89), 1)
  assert.equal(toMinutes(-5), 0)
  assert.equal(durationLabel(0), '0 min')
  assert.equal(durationLabel(45 * 60), '45 min')
  assert.equal(durationLabel(125 * 60), '2h 5m')
  assert.equal(durationLabel(180 * 60), '3h')
})

test('trends go up, down, stay flat, or are absent without data', () => {
  assert.deepEqual(trend(95, 70, value => `${value} min`), { label: '+25 min', direction: 'up' })
  assert.deepEqual(trend(10, 30), { label: '−20', direction: 'down' })
  assert.deepEqual(trend(5, 5), { label: 'Same', direction: 'flat' })
  assert.equal(trend(0, 0), null)
})

test('level trend compares report levels in tenths', () => {
  assert.deepEqual(levelTrend({ current: { value: 3.45 }, previous: { value: 3.1 } }), { label: '+0.4', direction: 'up' })
  assert.equal(levelTrend({ current: { value: 3.45 }, previous: null }), null)
})

test('activity rows keep the chosen weeks in minutes per kind', () => {
  const days = Array.from({ length: 56 }, (_, index) => ({
    date: `2026-${index < 26 ? '08' : '09'}-${String((index % 26) + 1).padStart(2, '0')}`,
    conversation: 120,
    lesson: 0,
    review: 30,
  }))
  const rows = activityRows(days, 4)
  assert.equal(rows.length, 28)
  assert.equal(rows.at(-1).date, days.at(-1).date)
  assert.deepEqual([rows[0].conversation, rows[0].lesson, rows[0].review], [2, 0, 1])
})

test('practice mix gives whole percentages and handles no practice', () => {
  const mix = practiceMix([{ conversation: 1800, lesson: 900, review: 300 }, { conversation: 0, lesson: 0, review: 0 }])
  assert.equal(mix.total, 3000)
  assert.deepEqual(mix.sectors.map(sector => [sector.name, sector.value, sector.count]), [
    ['Conversations', 60, '30 min'], ['Lessons', 30, '15 min'], ['Reviews', 10, '5 min'],
  ])
  assert.deepEqual(practiceMix([]).sectors.map(sector => sector.value), [0, 0, 0])
})

test('greeting uses the name from settings when one is set', () => {
  assert.equal(greeting('Muhammad Zain'), 'Welcome back, Muhammad Zain 👋')
  assert.equal(greeting('  '), 'Welcome back 👋')
  assert.equal(greeting(null), 'Welcome back 👋')
})
