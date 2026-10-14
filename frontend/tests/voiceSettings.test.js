import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
import vm from 'node:vm'
import {
  DEFAULT_VOICE, VOICE_CATALOG, isSelectableVoice, normalizeVoices, voiceName, voiceOptionGroups,
} from '../src/features/settings/voices.js'

// The source uses Vite-style extensionless imports, so load it in a VM with a swappable fetch.
const sandbox = { fetch: null, Response, AbortController }
async function loadSource(path, link) {
  const module = new vm.SourceTextModule(await readFile(new URL(path, import.meta.url), 'utf8'), {
    context: vm.createContext(sandbox), initializeImportMeta: meta => { meta.env = { VITE_API_URL: 'http://localhost:8000' } },
  })
  await module.link(link)
  await module.evaluate()
  return module
}
const client = await loadSource('../src/lib/apiClient.js', () => { throw new Error('apiClient has no imports') })
const voices = await loadSource('../src/features/settings/voices.js', () => { throw new Error('voices has no imports') })
const { fetchVoicePreview, getLearnerSettings, saveLearnerSettings, getVoiceSetting, saveVoiceSetting } = (await loadSource('../src/features/settings/api.js',
  specifier => (specifier.includes('apiClient') ? client : voices))).namespace

function respond(status, body) {
  respond.calls = []
  sandbox.fetch = async (url, options) => {
    respond.calls.push({ url, options })
    return new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
  }
}

test('only current female English voices are selectable', () => {
  assert.equal(DEFAULT_VOICE, 'af_heart')
  for (const id of ['af_heart', 'af_bella', 'bf_emma', 'bf_isabella']) assert.equal(isSelectableVoice(id), true, id)
  for (const id of ['am_adam', 'bm_george', 'af_v0bella', 'bf_v0emma', 'jf_alpha', 'af_', '', null]) assert.equal(isSelectableVoice(id), false, String(id))
  assert.equal(VOICE_CATALOG.every(voice => isSelectableVoice(voice.id)), true)
  assert.equal(VOICE_CATALOG[0].id, DEFAULT_VOICE)
})

test('voices get readable names and are grouped American then British', () => {
  assert.equal(voiceName('bf_isabella'), 'Isabella')
  assert.deepEqual(normalizeVoices(['bf_lily', { id: 'af_sky', name: ' Sky ' }, 'am_adam', 'af_v0bella', 'bf_lily']),
    [{ id: 'bf_lily', name: 'Lily' }, { id: 'af_sky', name: 'Sky' }])
  assert.deepEqual(normalizeVoices(null), [])
  const groups = voiceOptionGroups([{ id: 'bf_emma', name: 'Emma' }, { id: 'af_heart', name: 'Heart' }])
  assert.deepEqual(groups.map(group => group.label), ['American English', 'British English'])
  assert.deepEqual(groups[1].options, [{ value: 'bf_emma', label: 'Emma' }])
  assert.equal(voiceOptionGroups([{ id: 'af_heart', name: 'Heart' }]).length, 1)
})

test('settings API falls back to the default voice and explains missing endpoints', async () => {
  respond(200, { voice: 'am_adam' })
  assert.equal(await getVoiceSetting(), DEFAULT_VOICE)
  respond(200, { voice: 'bf_emma' })
  assert.equal(await getVoiceSetting(), 'bf_emma')
  respond(404, { detail: 'Not Found' })
  await assert.rejects(getVoiceSetting(), /aren’t available on the backend yet/)
  sandbox.fetch = async () => { throw new TypeError('Failed to fetch') }
  await assert.rejects(getVoiceSetting(), /can’t be reached/)
})

test('saving patches the voice and previews post the sample text', async () => {
  respond(200, { voice: 'bf_alice' })
  assert.equal(await saveVoiceSetting('bf_alice'), 'bf_alice')
  assert.equal(respond.calls[0].options.method, 'PATCH')
  assert.deepEqual(JSON.parse(respond.calls[0].options.body), { voice: 'bf_alice' })
  respond(200, {})
  await fetchVoicePreview({ voice: 'af_nova', text: 'Hello there' })
  assert.match(respond.calls[0].url, /\/api\/settings\/voice-preview$/)
  assert.deepEqual(JSON.parse(respond.calls[0].options.body), { voice: 'af_nova', text: 'Hello there' })
  respond(404)
  await assert.rejects(fetchVoicePreview({ voice: 'af_nova', text: 'Hi' }), /aren’t available on the backend yet/)
  respond(503)
  await assert.rejects(fetchVoicePreview({ voice: 'af_nova', text: 'Hi' }), /preview could not be created/)
})

test('learning settings read the saved goal and autosave only the changed field', async () => {
  respond(200, { fullName: 'Zain', dailyGoal: 15, difficulty: 'advanced', voice: 'af_heart' })
  assert.equal((await getLearnerSettings()).dailyGoal, 15)
  assert.match(respond.calls[0].url, /\/api\/settings$/)
  respond(200, { fullName: 'Zain', dailyGoal: 15, difficulty: 'advanced', voice: 'af_heart' })
  assert.equal((await saveLearnerSettings({ dailyGoal: 15 })).dailyGoal, 15)
  assert.equal(respond.calls[0].options.method, 'PATCH')
  assert.deepEqual(JSON.parse(respond.calls[0].options.body), { dailyGoal: 15 })
})
