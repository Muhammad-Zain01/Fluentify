import assert from 'node:assert/strict'
import { test } from 'node:test'
import { speechOptions } from '../src/features/settings/speechSetup.js'

const keys = { openrouter: { configured: true }, openai: { configured: false } }
const installed = { appleSilicon: true, parakeetPackage: true, parakeetModel: true, kokoroInstalled: true, kokoroRunning: true }
const states = (job, local) => Object.fromEntries(speechOptions(job, { keys, local }).map(option => [option.id, option.state]))
const localOption = (job, local) => speechOptions(job, { keys, local }).find(option => option.id === 'local')

test('cloud options are ready once their key is saved', () => {
  assert.deepEqual(states('stt', installed), { local: 'ready', openai: 'setup', openrouter: 'ready' })
  const openai = speechOptions('tts', { keys, local: installed }).find(option => option.id === 'openai')
  assert.equal(openai.steps[0].addKey, true)
})

test('local transcription lists what is missing and needs Apple Silicon', () => {
  const missing = localOption('stt', { ...installed, parakeetModel: false })
  assert.equal(missing.state, 'setup')
  assert.deepEqual(missing.steps.map(step => step.done), [true, true, false])
  assert.match(missing.steps[2].command, /download_parakeet\.py/)
  assert.equal(localOption('stt', { ...installed, appleSilicon: false, parakeetPackage: false }).state, 'unsupported')
})

test('the local voice is ready only while its service runs, however it was installed', () => {
  const stopped = localOption('tts', { ...installed, kokoroRunning: false })
  assert.equal(stopped.state, 'setup')
  assert.deepEqual(stopped.steps.map(step => step.done), [true, true, false])
  const fresh = localOption('tts', { ...installed, kokoroInstalled: false, kokoroRunning: false })
  assert.deepEqual(fresh.steps.map(step => step.done), [null, false, false])
  assert.equal(localOption('tts', { ...installed, kokoroInstalled: false }).state, 'ready')
})

test('local options show as unchecked until the backend answers', () => {
  assert.equal(states('stt', null).local, 'unknown')
})
