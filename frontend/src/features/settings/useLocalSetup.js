import { useCallback, useEffect, useState } from 'react'
import { getLocalSetup } from './aiApi'

/** What is installed on the backend's computer for local speech. `recheck` after installing something. */
export function useLocalSetup() {
  const [state, setState] = useState({ local: null, checking: true, error: null })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    getLocalSetup({ signal: controller.signal }).then(
      local => setState({ local, checking: false, error: null }),
      error => { if (!controller.signal.aborted) setState({ local: null, checking: false, error: error.message }) },
    )
    return () => controller.abort()
  }, [attempt])

  const recheck = useCallback(() => {
    setState(current => ({ ...current, checking: true }))
    setAttempt(value => value + 1)
  }, [])

  return { ...state, recheck }
}
