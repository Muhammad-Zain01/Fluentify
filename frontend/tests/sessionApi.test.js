import assert from 'node:assert/strict'
import { test } from 'node:test'
import { readFile } from 'node:fs/promises'
import vm from 'node:vm'

async function loadApi(fetch) {
  const context = vm.createContext({ fetch })
  const client = new vm.SourceTextModule(await readFile(new URL('../src/lib/apiClient.js', import.meta.url), 'utf8'), {
    context, initializeImportMeta: meta => { meta.env = { VITE_API_URL: 'http://localhost:8000/' } },
  })
  const module = new vm.SourceTextModule(await readFile(new URL('../src/features/sessions/api.js', import.meta.url), 'utf8'), { context })
  await module.link(() => client)
  await module.evaluate()
  return module.namespace
}

test('session API creates and lists sessions at the configured backend URL', async () => {
  const calls = []
  const api = await loadApi(async (url, options) => {
    calls.push({ url, options })
    return { ok: true, json: async () => ({ id: 'test-session' }) }
  })
  await api.createSession('Practice')
  await api.listSessions()
  assert.equal(calls[0].url, 'http://localhost:8000/api/voice/sessions')
  assert.equal(calls[0].options.method, 'POST')
  assert.deepEqual(JSON.parse(calls[0].options.body), { title: 'Practice' })
  assert.equal(calls[1].url, calls[0].url)
})

test('missing session routes give an actionable backend restart error', async () => {
  const api = await loadApi(async () => ({ ok: false, status: 404, json: async () => ({ detail: 'Not Found' }) }))
  await assert.rejects(api.listSessions(), /Restart the backend/)
})

test('storage errors preserve the backend message', async () => {
  const api = await loadApi(async () => ({ ok: false, status: 503, json: async () => ({ detail: 'Storage unavailable.' }) }))
  await assert.rejects(api.createSession(), /Storage unavailable/)
})

test('session API forwards abort signals and does not add JSON headers to GET', async () => {
  const controller = new AbortController()
  let options
  const api = await loadApi(async (_url, value) => {
    options = value
    return { ok: true, json: async () => [] }
  })
  await api.listSessions({ signal: controller.signal })
  assert.equal(options.signal, controller.signal)
  assert.equal(options.headers['Content-Type'], undefined)
})
