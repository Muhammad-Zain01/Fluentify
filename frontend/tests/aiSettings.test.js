import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  cloudVoiceLabel, missingKeys, providerOptions, settingsSection, startingVoice,
} from '../src/features/settings/aiSettings.js'

const keys = { openrouter: { configured: true }, openai: { configured: false }, anthropic: { configured: false } }

test('an unknown settings section falls back to the first one', () => {
  assert.equal(settingsSection('keys'), 'keys')
  assert.equal(settingsSection('other'), 'profile')
  assert.equal(settingsSection(null), 'profile')
})

test('providers without a saved key cannot be chosen, except the one already in use', () => {
  assert.deepEqual(providerOptions(['local', 'openai', 'openrouter'], keys, 'local').map(option => option.disabled), [false, true, false])
  assert.equal(providerOptions(['openai'], keys, 'openai')[0].disabled, false)
})

test('every provider in use without a key is reported once', () => {
  const preferences = { llmProvider: 'openai', sttProvider: 'openai', ttsProvider: 'local' }
  assert.deepEqual(missingKeys({ keys, preferences }), ['openai'])
  assert.deepEqual(missingKeys({ keys, preferences: { ...preferences, llmProvider: 'openrouter', sttProvider: 'local' } }), [])
})

test('a new speech model starts with a familiar or English voice', () => {
  assert.equal(startingVoice(['zf_xiaobei', 'af_heart']), 'af_heart')
  assert.equal(startingVoice(['de-DE-Grant', 'en-US-Harper']), 'en-US-Harper')
  assert.equal(startingVoice(['voice_1']), 'voice_1')
  assert.equal(startingVoice([]), undefined)
  assert.equal(cloudVoiceLabel('bf_emma'), 'Emma (bf_emma)')
  assert.equal(cloudVoiceLabel('Kore'), 'Kore')
})
