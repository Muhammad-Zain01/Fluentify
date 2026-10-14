import { useCallback, useState } from 'react'
import { loadPreferences, updatePreferences } from './preferences'

/** The microphone, its gain and tutor speed chosen in sessions, remembered for the next session. */
export function useSessionAudio() {
  const [audio, setAudio] = useState(() => {
    const { microphone, speechSpeed, micGain } = loadPreferences()
    return { microphone, speechSpeed, micGain }
  })

  const update = useCallback(patch => {
    setAudio(current => ({ ...current, ...patch }))
    try { updatePreferences(patch) } catch { /* Storage unavailable: keep the choice for this visit only. */ }
  }, [])

  return [audio, update]
}
