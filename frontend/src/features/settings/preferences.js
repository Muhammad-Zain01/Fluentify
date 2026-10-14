// Browser storage retains device/session audio choices. Learner settings use the backend API.
export const PREFERENCES_STORAGE_KEY = 'english-learning:preferences'

export const DAILY_GOAL_OPTIONS = [10, 15, 20, 30, 45, 60].map(minutes => ({ value: minutes, label: `${minutes} minutes` }))

export const DIFFICULTY_OPTIONS = [
  { value: 'beginner', label: 'Beginner', description: 'Short sentences, simple words and a slower pace.' },
  { value: 'intermediate', label: 'Intermediate', description: 'Everyday conversation with some new vocabulary.' },
  { value: 'advanced', label: 'Advanced', description: 'Natural speed, idioms and more nuanced topics.' },
]

// Kokoro speech speed for the tutor's replies.
export const SPEECH_SPEED_OPTIONS = [0.5, 0.75, 1, 1.25, 1.5].map(value => ({ value, label: `${value}×` }))

export const DEFAULT_MICROPHONE = 'default'

// Input gain multiplier applied to the microphone in sessions.
export const MIC_GAIN_RANGE = { min: 0.5, max: 3 }

/**
 * Microphone choices from enumerateDevices(). Chromium lists the operating system's
 * current default as an extra "default" device ("Default - MacBook Pro Microphone"),
 * so its name is shown in brackets; other browsers just show "System default".
 */
export function microphoneOptions(devices) {
  const inputs = devices.filter(device => device.kind === 'audioinput' && device.deviceId)
  const systemName = inputs.find(device => device.deviceId === DEFAULT_MICROPHONE)?.label.replace(/^Default\s*-\s*/i, '').trim()
  return [
    { value: DEFAULT_MICROPHONE, label: systemName ? `System default (${systemName})` : 'System default' },
    ...inputs.filter(device => device.deviceId !== DEFAULT_MICROPHONE)
      .map((device, index) => ({ value: device.deviceId, label: device.label || `Microphone ${index + 1}` })),
  ]
}

export function defaultPreferences() {
  return {
    fullName: '',
    dailyGoal: 30,
    difficulty: 'intermediate',
    microphone: DEFAULT_MICROPHONE,
    speechSpeed: 1,
    micGain: 1,
  }
}

const oneOf = options => value => options.some(option => option.value === value)
const text = maxLength => value => typeof value === 'string' && value.length <= maxLength

// Each saved value must pass its check, so stale or edited storage falls back to defaults.
const validators = {
  fullName: text(60),
  dailyGoal: oneOf(DAILY_GOAL_OPTIONS),
  difficulty: oneOf(DIFFICULTY_OPTIONS),
  microphone: text(256),
  speechSpeed: oneOf(SPEECH_SPEED_OPTIONS),
  micGain: value => Number.isFinite(value) && value >= MIC_GAIN_RANGE.min && value <= MIC_GAIN_RANGE.max,
}

export function normalizePreferences(values) {
  const defaults = defaultPreferences()
  const source = values && typeof values === 'object' ? values : {}
  return Object.fromEntries(Object.entries(defaults).map(([key, fallback]) => [key, validators[key](source[key]) ? source[key] : fallback]))
}

// Storage can be missing or throw on access (private mode, blocked site data).
export function loadPreferences(storage) {
  try {
    const source = storage ?? globalThis.localStorage
    return normalizePreferences(JSON.parse(source?.getItem(PREFERENCES_STORAGE_KEY) ?? 'null'))
  } catch {
    return defaultPreferences()
  }
}

// Returns the normalized values that were written; throws if storage is unavailable.
export function savePreferences(values, storage) {
  const preferences = normalizePreferences(values)
  const target = storage ?? globalThis.localStorage
  target.setItem(PREFERENCES_STORAGE_KEY, JSON.stringify(preferences))
  return preferences
}

/** Saves some values on top of what is stored; returns everything that was written. */
export function updatePreferences(patch, storage) {
  return savePreferences({ ...loadPreferences(storage), ...patch }, storage)
}
