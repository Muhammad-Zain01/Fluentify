import { explainOffline, request, requestAudio } from '../../lib/apiClient'

const send = (path, options) => request(`/api/settings/ai${path}`, options).catch(explainOffline)

export const getAiSettings = ({ signal } = {}) => send('', { signal })
export const saveAiSettings = changes => send('', { method: 'PATCH', body: JSON.stringify(changes) })
// The key goes in the request body only, never in the address, and is not stored in the browser.
export const saveApiKey = (provider, apiKey) => send(`/keys/${provider}`, { method: 'PUT', body: JSON.stringify({ apiKey }) })
export const deleteApiKey = provider => send(`/keys/${provider}`, { method: 'DELETE' })

export const getLocalSetup = ({ signal } = {}) => send('/local-setup', { signal })

export async function listProviderModels(provider, kind, { signal } = {}) {
  const payload = await send(`/models?${new URLSearchParams({ provider, kind })}`, { signal })
  return payload.models
}

export function fetchCloudVoicePreview({ provider, model, voice, text, signal }) {
  return requestAudio('/api/settings/ai/voice-preview', { provider, model, voice, text }, { signal, failure: 'The preview could not be created.' })
}
