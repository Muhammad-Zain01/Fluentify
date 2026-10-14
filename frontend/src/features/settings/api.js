import { API_URL, ApiError, request } from '../../lib/apiClient'
import { DEFAULT_VOICE, isSelectableVoice } from './voices'

// Settings endpoints share one durable learner record on the backend.
const UNAVAILABLE = 'Settings aren’t available on the backend yet.'
const OFFLINE = 'The backend can’t be reached. Check that it is running.'

function explain(error) {
  if (error?.name === 'AbortError') throw error
  if (error instanceof ApiError) throw error.status === 404 ? new ApiError(UNAVAILABLE, 404) : error
  throw new ApiError(OFFLINE, 0)
}

export async function getLearnerSettings({ signal } = {}) {
  return request('/api/settings', { signal }).catch(explain)
}

export async function saveLearnerSettings(changes) {
  return request('/api/settings', { method: 'PATCH', body: JSON.stringify(changes) }).catch(explain)
}

/** The saved tutor voice, or the default when none is saved. */
export async function getVoiceSetting({ signal } = {}) {
  const settings = await getLearnerSettings({ signal })
  return isSelectableVoice(settings?.voice) ? settings.voice : DEFAULT_VOICE
}

export async function listVoices({ signal } = {}) {
  const payload = await request('/api/settings/voices', { signal }).catch(explain)
  return Array.isArray(payload) ? payload : payload?.voices
}

export async function saveVoiceSetting(voice) {
  const settings = await saveLearnerSettings({ voice })
  return isSelectableVoice(settings?.voice) ? settings.voice : voice
}

/** Sample audio for a voice; doesn't change the saved preference. */
export async function fetchVoicePreview({ voice, text, signal }) {
  const response = await fetch(`${API_URL}/api/settings/voice-preview`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ voice, text }), signal,
  }).catch(explain)
  if (response.status === 404) throw new ApiError(UNAVAILABLE, 404)
  if (!response.ok) throw new ApiError('The preview could not be created. Check that the speech service is running.', response.status)
  return response.blob()
}
