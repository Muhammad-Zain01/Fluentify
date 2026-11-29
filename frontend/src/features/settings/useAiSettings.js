import { useCallback, useEffect, useRef, useState } from 'react'
import { deleteApiKey, getAiSettings, saveAiSettings, saveApiKey } from './aiApi'

/** AI provider choices and key status. Changes run one at a time so an older reply never wins. */
export function useAiSettings() {
  const [state, setState] = useState({ settings: null, loading: true, error: null })
  const [saving, setSaving] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const queue = useRef(Promise.resolve())

  useEffect(() => {
    const controller = new AbortController()
    getAiSettings({ signal: controller.signal }).then(
      settings => setState({ settings, loading: false, error: null }),
      error => { if (!controller.signal.aborted) setState(current => ({ ...current, loading: false, error: error.message })) },
    )
    return () => controller.abort()
  }, [attempt])

  /** Resolves to the new settings; rejects with the backend's message so each form can show it. */
  const run = useCallback(operation => {
    const result = queue.current.then(async () => {
      setSaving(true)
      try {
        const settings = await operation()
        setState({ settings, loading: false, error: null })
        return settings
      } finally {
        setSaving(false)
      }
    })
    queue.current = result.catch(() => {})
    return result
  }, [])

  return {
    ...state,
    saving,
    retry: useCallback(() => {
      setState(current => ({ ...current, loading: true, error: null }))
      setAttempt(value => value + 1)
    }, []),
    update: useCallback(changes => run(() => saveAiSettings(changes)), [run]),
    saveKey: useCallback((provider, key) => run(() => saveApiKey(provider, key)), [run]),
    removeKey: useCallback(provider => run(() => deleteApiKey(provider)), [run]),
  }
}
