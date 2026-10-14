import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
import vm from 'node:vm'

const sandbox = { fetch: null, Response, AbortController }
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

test('dashboard credits API requests the backend contract', async () => {
  let request
  sandbox.fetch = async (url, options) => {
    request = { url, options }
    return new Response(JSON.stringify({ creditsRemaining: 74.57, creditsUsed: 25.5 }), { status: 200 })
  }
  assert.deepEqual(await dashboard.namespace.getDashboardCredits(), { creditsRemaining: 74.57, creditsUsed: 25.5 })
  assert.equal(request.url, 'http://localhost:8000/api/dashboard/openrouter-credits')
  assert.equal(request.options.signal, undefined)
})

test('dashboard credits API preserves backend errors', async () => {
  sandbox.fetch = async () => new Response(JSON.stringify({ detail: 'Dashboard credits are unavailable.' }), { status: 503 })
  await assert.rejects(dashboard.namespace.getDashboardCredits(), error => {
    assert.equal(error.status, 503)
    assert.equal(error.message, 'Dashboard credits are unavailable.')
    return true
  })
})
