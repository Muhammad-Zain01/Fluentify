import assert from 'node:assert/strict'
import { test } from 'node:test'
import { readFile } from 'node:fs/promises'
import vm from 'node:vm'
import { isSessionId, paths } from '../src/app/paths.js'
import { ApiError } from '../src/lib/apiClient.js'
import { replace } from 'react-router'

const sessionId = 'e2a05cca-9e75-467f-856c-a6aa062a4887'

async function loadModule(path, dependencies, context) {
  const module = new vm.SourceTextModule(await readFile(new URL(path, import.meta.url), 'utf8'), { context })
  await module.link(specifier => {
    const key = Object.keys(dependencies).sort((a, b) => b.length - a.length).find(name => specifier.includes(name))
    if (!key) throw new Error(`Unexpected import: ${specifier}`)
    return dependencies[key]
  })
  await module.evaluate()
  return module.namespace
}

function exportsModule(values, context) {
  return new vm.SyntheticModule(Object.keys(values), function () {
    for (const [name, value] of Object.entries(values)) this.setExport(name, value)
  }, { context })
}

test('session paths validate UUIDs and safely encode route parameters', () => {
  assert.equal(paths.practice(sessionId), `/sessions/${sessionId}`)
  assert.equal(paths.practice('../bad'), '/sessions/..%2Fbad')
  assert.equal(paths.session({ id: sessionId, lesson_id: 'giving-opinions' }), `/lessons/giving-opinions/${sessionId}`)
  assert.equal(paths.session({ id: sessionId, title: 'Lesson: a normal chat', lesson_id: null }), `/sessions/${sessionId}`)
  assert.equal(isSessionId(sessionId), true)
  assert.equal(isSessionId('invalid'), false)
  assert.equal(isSessionId(undefined), false)
})

test('session loader forwards navigation cancellation; practice route never creates or lists sessions', async () => {
  const context = vm.createContext({ Response, URL })
  const calls = []
  const lookups = []
  const api = exportsModule({
    listSessions: async options => { calls.push(options); return [] },
    getSession: async (id, options) => { lookups.push({ id, options }); return { id, lesson_id: null } },
  }, context)
  const routePaths = exportsModule({ isSessionId, paths }, context)
  const router = exportsModule({ replace }, context)
  const client = exportsModule({ ApiError }, context)
  const loaders = await loadModule('../src/features/sessions/loaders.js', { api, paths: routePaths, 'react-router': router, apiClient: client }, context)
  const request = new Request('http://localhost/sessions')
  await loaders.sessionsLoader({ request })
  assert.equal(calls[0].signal, request.signal)
  assert.equal((await loaders.practiceLoader({ params: { sessionId }, request })).id, sessionId)
  assert.equal(lookups[0].id, sessionId)
  assert.equal(lookups[0].options.signal, request.signal)
  assert.equal(calls.length, 1)
  await assert.rejects(loaders.practiceLoader({ params: { sessionId: 'invalid' }, request }), error => error.status === 404)
  assert.equal(lookups.length, 1, 'invalid IDs never reach the API')
  const overview = await loaders.overviewLoader({ request })
  assert.equal(overview.sessions.length, 0)
  assert.equal(Number.isNaN(Date.parse(overview.asOf)), false)
  const shouldReload = (current, next) => loaders.shouldRevalidateSessions({
    currentUrl: new URL(current, 'http://localhost'), nextUrl: new URL(next, 'http://localhost'), defaultShouldRevalidate: true,
  })
  assert.equal(shouldReload('/sessions', '/sessions?q=travel'), false)
  assert.equal(shouldReload('/sessions?q=travel', '/sessions'), false)
  assert.equal(shouldReload('/dashboard', '/sessions?q=travel'), true)
  assert.equal(shouldReload('/sessions?q=travel', '/sessions?q=travel'), true)
  assert.equal(shouldReload('/sessions?q=travel', '/sessions?q=travel&page=2'), true)
})

test('old session links to lessons and reviews replace the URL before ordinary chat mounts', async () => {
  for (const title of ['Renamed exercise', 'Review: Connect your ideas']) {
    const context = vm.createContext({ Response, URL })
    const api = exportsModule({ listSessions: async () => { assert.fail('must not depend on the recent list') }, getSession: async () => ({ id: sessionId, title, lesson_id: 'linking-ideas' }) }, context)
    const loaders = await loadModule('../src/features/sessions/loaders.js', {
      api, paths: exportsModule({ paths, isSessionId }, context),
      'react-router': exportsModule({ replace }, context), apiClient: exportsModule({ ApiError }, context),
    }, context)
    const result = await loaders.practiceLoader({ params: { sessionId }, request: new Request(`http://localhost/sessions/${sessionId}`) })
    assert.equal(result.headers.get('Location'), paths.lesson('linking-ideas', sessionId))
    assert.equal(result.headers.get('X-Remix-Replace'), 'true')
  }
})

test('session routing reports missing records and preserves outages and aborted requests', async () => {
  for (const failure of [new ApiError('Missing', 404), new ApiError('Unavailable', 503), new DOMException('Aborted', 'AbortError')]) {
    const context = vm.createContext({ Response, URL })
    const api = exportsModule({ listSessions: async () => [], getSession: async () => { throw failure } }, context)
    const loaders = await loadModule('../src/features/sessions/loaders.js', {
      api, paths: exportsModule({ paths, isSessionId }, context),
      'react-router': exportsModule({ replace }, context), apiClient: exportsModule({ ApiError }, context),
    }, context)
    await assert.rejects(loaders.practiceLoader({ params: { sessionId }, request: new Request('http://localhost/') }),
      error => failure.status === 404 ? error.status === 404 : error === failure)
  }
})

async function loadCreateHook(createSession) {
  const context = vm.createContext({ AbortController })
  const states = []
  const effects = []
  const navigations = []
  const react = exportsModule({
    useRef: initial => ({ current: initial }),
    useState: initial => {
      const index = states.push(initial) - 1
      return [initial, value => { states[index] = value }]
    },
    useEffect: fn => effects.push(fn()),
  }, context)
  const router = exportsModule({ useNavigate: () => async path => { navigations.push(path) } }, context)
  const api = exportsModule({ createSession }, context)
  const routePaths = exportsModule({ paths }, context)
  const module = await loadModule('../src/features/sessions/useCreateSession.js', { react, 'react-router': router, api, paths: routePaths }, context)
  return { hook: module.useCreateSession(), states, navigations, cleanup: () => effects.forEach(fn => fn?.()) }
}

test('session creation guards repeated clicks and navigates only after success', async () => {
  let resolve
  let count = 0
  let resetCount = 0
  const response = new Promise(done => { resolve = done })
  const app = await loadCreateHook(async () => { count++; return response })
  try {
    const pending = app.hook.startNewSession(() => { resetCount++ })
    await app.hook.startNewSession()
    assert.equal(count, 1)
    assert.equal(app.states[0], true)
    assert.equal(resetCount, 0)
    resolve({ id: sessionId })
    await pending
    assert.equal(resetCount, 1)
    assert.deepEqual(app.navigations, [paths.practice(sessionId)])
    assert.equal(app.states[0], false)
  } finally { app.cleanup() }
})

test('failed session creation preserves the existing conversation and allows retry', async () => {
  let count = 0
  let resetCount = 0
  const app = await loadCreateHook(async () => {
    if (++count === 1) throw new Error('Storage unavailable.')
    return { id: sessionId }
  })
  try {
    await app.hook.startNewSession(() => { resetCount++ })
    assert.equal(app.states[1], 'Storage unavailable.')
    assert.equal(app.states[0], false)
    assert.equal(resetCount, 0)
    assert.equal(app.navigations.length, 0)
    await app.hook.startNewSession(() => { resetCount++ })
    assert.equal(resetCount, 1)
    assert.equal(app.states[1], '')
    assert.equal(app.navigations.length, 1)
  } finally { app.cleanup() }
})

test('unmount cancels pending session requests and ignores late responses', async () => {
  let resolve
  let signal
  let resetCount = 0
  const app = await loadCreateHook((_title, options) => {
    signal = options.signal
    return new Promise(done => { resolve = done })
  })
  const pending = app.hook.startNewSession(() => { resetCount++ })
  app.cleanup()
  assert.equal(signal.aborted, true)
  resolve({ id: sessionId })
  await pending
  assert.equal(resetCount, 0)
  assert.equal(app.navigations.length, 0)
})
