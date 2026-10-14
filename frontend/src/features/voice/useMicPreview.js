import { useCallback, useEffect, useRef, useState } from 'react'
import { createMicGain } from './micGain'

/**
 * Opens the chosen microphone on its own, outside a conversation, so the learner
 * can watch the level meter while adjusting gain. Nothing is recorded or sent.
 */
export function useMicPreview(microphone, gain) {
  const session = useRef(null)
  const gainRef = useRef(gain)
  const [status, setStatus] = useState('off')

  const release = useCallback(() => {
    const current = session.current
    session.current = null
    current?.mic?.destroy()
    current?.stream?.getTracks().forEach(track => track.stop())
    void current?.context?.close().catch(() => {})
  }, [])

  const stop = useCallback(() => {
    release()
    setStatus('off')
  }, [release])

  const start = useCallback(async () => {
    release()
    const attempt = {}
    session.current = attempt
    setStatus('starting')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: {
        channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true,
        ...(microphone && microphone !== 'default' ? { deviceId: { ideal: microphone } } : {}),
      } })
      if (session.current !== attempt) {
        stream.getTracks().forEach(track => track.stop())
        return
      }
      const context = new (window.AudioContext || window.webkitAudioContext)()
      session.current = { stream, context, mic: createMicGain(context, stream, gainRef.current) }
      setStatus('on')
    } catch {
      if (session.current !== attempt) return
      session.current = null
      setStatus('error')
    }
  }, [microphone, release])

  useEffect(() => {
    gainRef.current = gain
    session.current?.mic?.setGain(gain)
  }, [gain])

  // A new microphone choice while testing reopens the test on that device.
  useEffect(() => {
    if (session.current?.mic) void start()
  }, [start])

  useEffect(() => release, [release])

  const getLevel = useCallback(() => session.current?.mic?.level() ?? null, [])
  return { status, start, stop, getLevel }
}
