import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchVoicePreview } from './api'

/**
 * Plays one voice sample at a time. Starting a new preview or calling stop()
 * cancels the pending request and silences the current sample; leaving the page does too.
 */
export function useVoicePreview(fetchPreview = fetchVoicePreview) {
  const [status, setStatus] = useState('idle')
  const [error, setError] = useState(null)
  const current = useRef({ controller: null, audio: null, url: null })

  const release = useCallback(() => {
    const { controller, audio, url } = current.current
    controller?.abort()
    if (audio) {
      audio.onended = null
      audio.onerror = null
      audio.pause()
    }
    if (url) URL.revokeObjectURL(url)
    current.current = { controller: null, audio: null, url: null }
  }, [])

  const stop = useCallback(() => {
    release()
    setStatus('idle')
  }, [release])

  const play = useCallback(async (voice, text) => {
    release()
    const controller = new AbortController()
    current.current.controller = controller
    setError(null)
    setStatus('loading')
    try {
      const blob = await fetchPreview({ voice, text, signal: controller.signal })
      if (controller.signal.aborted) return
      const url = URL.createObjectURL(blob)
      const audio = new Audio(url)
      current.current = { controller: null, audio, url }
      audio.onended = stop
      audio.onerror = () => {
        stop()
        setError('The preview could not be played.')
      }
      await audio.play()
      setStatus('playing')
    } catch (failure) {
      if (failure?.name === 'AbortError' || controller.signal.aborted) return
      release()
      setStatus('idle')
      setError(failure?.name === 'NotAllowedError' ? 'Your browser blocked playback. Press Preview again.' : failure.message)
    }
  }, [fetchPreview, release, stop])

  useEffect(() => release, [release])

  return { status, error, clearError: () => setError(null), play, stop }
}
