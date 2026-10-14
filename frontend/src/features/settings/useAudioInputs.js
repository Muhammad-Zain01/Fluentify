import { useCallback, useEffect, useState } from 'react'
import { DEFAULT_MICROPHONE } from './preferences'

const systemDefault = { value: DEFAULT_MICROPHONE, label: 'System default' }

/**
 * Lists microphones without asking for permission; browsers hide labels until
 * access is granted, so call `refresh` again once the microphone has been used.
 */
export function useAudioInputs() {
  const [options, setOptions] = useState([systemDefault])

  const refresh = useCallback(async () => {
    const devices = navigator.mediaDevices
    if (!devices?.enumerateDevices) return
    try {
      const inputs = (await devices.enumerateDevices())
        .filter(device => device.kind === 'audioinput' && device.deviceId && device.deviceId !== DEFAULT_MICROPHONE)
        .map((device, index) => ({ value: device.deviceId, label: device.label || `Microphone ${index + 1}` }))
      setOptions([systemDefault, ...inputs])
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
