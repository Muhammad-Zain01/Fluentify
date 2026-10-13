import assert from 'node:assert/strict'
import { test } from 'node:test'
import { readFile } from 'node:fs/promises'
import vm from 'node:vm'
import { isSessionId, paths } from '../src/app/paths.js'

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
  assert.equal(isSessionId(sessionId), true)
  assert.equal(isSessionId('invalid'), false)
  assert.equal(isSessionId(undefined), false)
})

test('session loader forwards navigation cancellation; practice route never creates or lists sessions', async () => {
  const context = vm.createContext({ Response, URL })
  const calls = []
  const api = exportsModule({ listSessions: async options => { calls.push(options); return [] } }, context)
  const routePaths = exportsModule({ isSessionId }, context)
  const loaders = await loadModule('../src/features/sessions/loaders.js', { api, paths: routePaths }, context)
  const request = new Request('http://localhost/sessions')
  await loaders.sessionsLoader({ request })
  assert.equal(calls[0].signal, request.signal)
  assert.equal(loaders.practiceLoader({ params: { sessionId } }).id, sessionId)
  assert.equal(calls.length, 1)
  assert.throws(() => loaders.practiceLoader({ params: { sessionId: 'invalid' } }), error => error.status === 404)
  const overview = await loaders.overviewLoader({ request })
  assert.equal(overview.sessions.length, 0)
  assert.equal(Number.isNaN(Date.parse(overview.asOf)), false)
  const listCalls = calls.length
  const dashboard = loaders.dashboardLoader()
  assert.equal(Number.isNaN(Date.parse(dashboard.asOf)), false)
  assert.equal(calls.length, listCalls, 'dashboard preview must load without requesting the sessions backend')
  const shouldReload = (current, next) => loaders.shouldRevalidateSessions({
    currentUrl: new URL(current, 'http://localhost'), nextUrl: new URL(next, 'http://localhost'), defaultShouldRevalidate: true,
  })
  assert.equal(shouldReload('/sessions', '/sessions?q=travel'), false)
  assert.equal(shouldReload('/sessions?q=travel', '/sessions'), false)
  assert.equal(shouldReload('/dashboard', '/sessions?q=travel'), true)
  assert.equal(shouldReload('/sessions?q=travel', '/sessions?q=travel'), true)
  assert.equal(shouldReload('/sessions?q=travel', '/sessions?q=travel&page=2'), true)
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
