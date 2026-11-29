import { API_URL, ApiError, request } from '../../lib/apiClient'

const OFFLINE = 'The backend can’t be reached. Check that it is running.'

function explain(error) {
  if (error instanceof ApiError || error?.name === 'AbortError') throw error
  throw new ApiError(OFFLINE, 0)
}

const send = (path, options) => request(`/api/settings/ai${path}`, options).catch(explain)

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

export async function fetchCloudVoicePreview({ provider, model, voice, text, signal }) {
  const response = await fetch(`${API_URL}/api/settings/ai/voice-preview`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ provider, model, voice, text }), signal,
  }).catch(explain)
  if (!response.ok) {
    const detail = await response.json().then(body => body.detail, () => null)
    throw new ApiError(typeof detail === 'string' ? detail : 'The preview could not be created.', response.status)
  }
  return response.blob()
}
