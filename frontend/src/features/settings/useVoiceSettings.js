import { useCallback, useEffect, useState } from 'react'
import { getVoiceSetting, listVoices, saveVoiceSetting } from './api'
import { DEFAULT_VOICE, VOICE_CATALOG, normalizeVoices } from './voices'

/**
 * Loads the saved tutor voice and the voice list. The list falls back to the
 * bundled catalog; a failed voice load keeps the default and reports the error.
 */
export function useVoiceSettings() {
  const [state, setState] = useState({ loading: true, saved: DEFAULT_VOICE, voices: VOICE_CATALOG, loadError: null })
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      const [voice, voices] = await Promise.allSettled([
        getVoiceSetting({ signal: controller.signal }), listVoices({ signal: controller.signal }),
      ])
      if (controller.signal.aborted) return
      const available = voices.status === 'fulfilled' ? normalizeVoices(voices.value) : []
      setState({
        loading: false,
        saved: voice.status === 'fulfilled' ? voice.value : DEFAULT_VOICE,
        voices: available.length ? available : VOICE_CATALOG,
        loadError: voice.status === 'rejected' ? voice.reason.message : null,
      })
    }
    void load()
    return () => controller.abort()
  }, [attempt])

  const retry = useCallback(() => {
    setState(current => ({ ...current, loading: true, loadError: null }))
    setAttempt(value => value + 1)
  }, [])

  const save = useCallback(async voice => {
    setSaving(true)
    setSaveError(null)
    try {
      const saved = await saveVoiceSetting(voice)
      setState(current => ({ ...current, saved, loadError: null }))
      return true
    } catch (error) {
      setSaveError(error.message)
      return false
    } finally {
      setSaving(false)
    }
  }, [])

  return { ...state, saving, saveError, clearSaveError: () => setSaveError(null), retry, save }
}
