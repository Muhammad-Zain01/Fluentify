import assert from 'node:assert/strict'
import { test } from 'node:test'
import { PREFERENCES_STORAGE_KEY, defaultPreferences, loadPreferences, normalizePreferences, savePreferences, updatePreferences } from '../src/features/settings/preferences.js'

function memoryStorage(initial = {}) {
  const data = new Map(Object.entries(initial))
  return { getItem: key => data.get(key) ?? null, setItem: (key, value) => data.set(key, String(value)), data }
}

test('preferences fall back to defaults when storage is empty, corrupt or unavailable', () => {
  assert.deepEqual(loadPreferences(memoryStorage()), defaultPreferences())
  assert.deepEqual(loadPreferences(memoryStorage({ [PREFERENCES_STORAGE_KEY]: '{not json' })), defaultPreferences())
  assert.deepEqual(loadPreferences({ getItem: () => { throw new Error('blocked') } }), defaultPreferences())
})

test('preferences keep valid saved values and drop unknown or invalid ones', () => {
  const preferences = normalizePreferences({
    fullName: 'Zain', dailyGoal: 45, difficulty: 'expert', microphone: 'usb-mic', speechSpeed: 1.25, noiseReduction: false,
  })
  assert.deepEqual(preferences, { fullName: 'Zain', dailyGoal: 45, difficulty: 'intermediate', microphone: 'usb-mic', speechSpeed: 1.25 })
  assert.equal(normalizePreferences({ dailyGoal: 25 }).dailyGoal, 30)
  assert.equal(normalizePreferences({ speechSpeed: 1.1 }).speechSpeed, 1)
  assert.equal(normalizePreferences({ fullName: 'x'.repeat(61) }).fullName, '')
})

test('saved preferences round-trip through storage', () => {
  const storage = memoryStorage()
  const saved = savePreferences({ ...defaultPreferences(), difficulty: 'advanced', speechSpeed: 0.75 }, storage)
  assert.equal(saved.difficulty, 'advanced')
  assert.deepEqual(loadPreferences(storage), saved)
  assert.equal(updatePreferences({ microphone: 'usb-mic' }, storage).difficulty, 'advanced')
  assert.equal(loadPreferences(storage).microphone, 'usb-mic')
})
