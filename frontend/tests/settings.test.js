import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  PREFERENCES_STORAGE_KEY, defaultPreferences, loadPreferences, microphoneOptions, normalizePreferences, savePreferences, updatePreferences,
} from '../src/features/settings/preferences.js'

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
  const preferences = normalizePreferences({ microphone: 'usb-mic', speechSpeed: 1.25, micGain: 99, fullName: 'Zain' })
  assert.deepEqual(preferences, { microphone: 'usb-mic', speechSpeed: 1.25, micGain: 1 })
  assert.equal(normalizePreferences({ speechSpeed: 1.1 }).speechSpeed, 1)
  assert.equal(normalizePreferences({ microphone: 'x'.repeat(257) }).microphone, 'default')
})

test('saved preferences round-trip through storage', () => {
  const storage = memoryStorage()
  const saved = savePreferences({ ...defaultPreferences(), speechSpeed: 0.75 }, storage)
  assert.equal(saved.speechSpeed, 0.75)
  assert.deepEqual(loadPreferences(storage), saved)
  assert.equal(updatePreferences({ microphone: 'usb-mic' }, storage).speechSpeed, 0.75)
  assert.equal(loadPreferences(storage).microphone, 'usb-mic')
})

test('system default microphone names the device it currently uses', () => {
  const mic = (deviceId, label) => ({ kind: 'audioinput', deviceId, label })
  assert.deepEqual(microphoneOptions([
    mic('default', 'Default - MacBook Pro Microphone (Built-in)'), mic('built-in', 'MacBook Pro Microphone (Built-in)'),
    mic('ronin', 'RONiN VIVID (Bluetooth)'), { kind: 'audiooutput', deviceId: 'speaker', label: 'Speakers' },
  ]), [
    { value: 'default', label: 'System default (MacBook Pro Microphone (Built-in))' },
    { value: 'built-in', label: 'MacBook Pro Microphone (Built-in)' },
    { value: 'ronin', label: 'RONiN VIVID (Bluetooth)' },
  ])
  // Without a "default" entry (Safari, Firefox) or before permission, there is no name to show.
  assert.deepEqual(microphoneOptions([mic('a', '')]), [{ value: 'default', label: 'System default' }, { value: 'a', label: 'Microphone 1' }])
  assert.deepEqual(microphoneOptions([mic('default', '')]), [{ value: 'default', label: 'System default' }])
})
