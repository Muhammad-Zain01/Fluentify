import { explainOffline, featureRequest, requestAudio } from '../../lib/apiClient'
import { DEFAULT_VOICE, isSelectableVoice } from './voices'

// Settings endpoints share one durable learner record on the backend.
const settingsRequest = featureRequest('/api/settings', 'settings')
const send = (path, options) => settingsRequest(path, options).catch(explainOffline)

export async function getLearnerSettings({ signal } = {}) {
  return send('', { signal })
}

export async function saveLearnerSettings(changes) {
  return send('', { method: 'PATCH', body: JSON.stringify(changes) })
}

/** The saved tutor voice, or the default when none is saved. */
export async function getVoiceSetting({ signal } = {}) {
  const settings = await getLearnerSettings({ signal })
  return isSelectableVoice(settings?.voice) ? settings.voice : DEFAULT_VOICE
}

export async function listVoices({ signal } = {}) {
  const payload = await send('/voices', { signal })
  return Array.isArray(payload) ? payload : payload?.voices
}

export async function saveVoiceSetting(voice) {
  const settings = await saveLearnerSettings({ voice })
  return isSelectableVoice(settings?.voice) ? settings.voice : voice
}

/** Sample audio for a voice; doesn't change the saved preference. */
export function fetchVoicePreview({ voice, text, signal }) {
  return requestAudio('/api/settings/voice-preview', { voice, text }, {
    signal, failure: 'The preview could not be created. Check that the speech service is running.',
  })
}
