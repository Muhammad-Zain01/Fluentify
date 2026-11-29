// Provider choices and Settings sections. The backend validates every saved choice.
export const SETTINGS_SECTIONS = ['profile', 'keys', 'models', 'speech']

export function settingsSection(value) {
  return SETTINGS_SECTIONS.includes(value) ? value : SETTINGS_SECTIONS[0]
}

export const API_KEY_PROVIDERS = [
  { id: 'openrouter', name: 'OpenRouter', description: 'One key for many models, including speech.', placeholder: 'sk-or-…', url: 'https://openrouter.ai/keys' },
  { id: 'openai', name: 'OpenAI', description: 'GPT models, transcription and speech.', placeholder: 'sk-…', url: 'https://platform.openai.com/api-keys' },
  { id: 'anthropic', name: 'Anthropic', description: 'Claude models for the tutor. No speech models.', placeholder: 'sk-ant-…', url: 'https://platform.claude.com/settings/keys' },
]

export const LLM_PROVIDER_IDS = ['openrouter', 'openai', 'anthropic']
export const SPEECH_PROVIDER_IDS = ['local', 'openai', 'openrouter']

export function providerName(id) {
  return id === 'local' ? 'This computer' : API_KEY_PROVIDERS.find(provider => provider.id === id)?.name ?? id
}

/** A cloud provider can be chosen once its key is saved; the current choice stays selectable. */
export function providerOptions(ids, keys, selected) {
  return ids.map(id => ({ value: id, label: providerName(id), disabled: id !== 'local' && id !== selected && !keys?.[id]?.configured }))
}

/** Providers the app is set to use that have no saved key, so their features will fail. */
export function missingKeys(settings) {
  const { llmProvider, sttProvider, ttsProvider } = settings.preferences
  return [...new Set([llmProvider, sttProvider, ttsProvider])].filter(id => id !== 'local' && !settings.keys[id]?.configured)
}

const PREFERRED_VOICES = ['af_heart', 'coral', 'Kore', 'nadine']

/** The voice to start with after choosing a cloud speech model: a familiar one, then any English one. */
export function startingVoice(voices) {
  return PREFERRED_VOICES.find(voice => voices.includes(voice)) ?? voices.find(voice => voice.startsWith('en')) ?? voices[0]
}

/** "af_heart" → "af_heart · Heart"; other providers' voice IDs are already readable. */
export function cloudVoiceLabel(id) {
  const kokoro = /^[ab][fm]_([a-z]+)$/.exec(id)
  if (kokoro) return `${kokoro[1][0].toUpperCase()}${kokoro[1].slice(1)} (${id})`
  return id
}
