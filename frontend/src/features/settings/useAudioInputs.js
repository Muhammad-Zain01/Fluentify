import { useCallback, useEffect, useState } from 'react'
import { microphoneOptions } from './preferences'

/**
 * Lists microphones without asking for permission; browsers hide labels until
 * access is granted, so call `refresh` again once the microphone has been used.
 */
export function useAudioInputs() {
  const [options, setOptions] = useState(() => microphoneOptions([]))

  const refresh = useCallback(async () => {
    const devices = navigator.mediaDevices
    if (!devices?.enumerateDevices) return
    try {
      setOptions(microphoneOptions(await devices.enumerateDevices()))
    } catch { /* Keep the system default when devices can't be listed. */ }
  }, [])

  useEffect(() => {
    // refresh sets state only after the async device lookup.
    // oxlint-disable-next-line react/set-state-in-effect
    void refresh()
    navigator.mediaDevices?.addEventListener?.('devicechange', refresh)
    return () => navigator.mediaDevices?.removeEventListener?.('devicechange', refresh)
  }, [refresh])

  return [options, refresh]
}
