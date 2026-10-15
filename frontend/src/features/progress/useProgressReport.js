import { useCallback, useEffect, useRef, useState } from 'react'
import { getProgressStatus, refreshProgressReport } from './api'

export const POLL_MS = 3000

/**
 * Status of the weekly report with Refresh and polling while one generates.
 * `onFinished` runs when a generation ends, so the page can reload history.
 */
export function useProgressReport(initial, { onFinished } = {}) {
  const [status, setStatus] = useState(initial?.status ?? { latest: null, running: null, failed: null })
  const [error, setError] = useState(initial?.error ?? null)
  const [starting, setStarting] = useState(false)
  const [notice, setNotice] = useState(null)
  const finished = useRef(onFinished)
  useEffect(() => { finished.current = onFinished }, [onFinished])

  // Reloaded page data (after a report finishes or a retry) replaces the local status.
  const [source, setSource] = useState(initial)
  if (source !== initial) {
    setSource(initial)
    if (initial?.status) setStatus(initial.status)
    setError(initial?.error ?? null)
  }

  const running = Boolean(status.running)

  useEffect(() => {
    if (!running) return undefined
    let cancelled = false
    const controller = new AbortController()
    const timer = setInterval(async () => {
      try {
        const next = await getProgressStatus({ signal: controller.signal })
        if (cancelled) return
        setStatus(next)
        setError(null)
        if (!next.running) finished.current?.()
      } catch (failure) {
        if (!cancelled && failure.name !== 'AbortError') setError(failure.message || 'Could not check the report.')
      }
    }, POLL_MS)
    return () => { cancelled = true; controller.abort(); clearInterval(timer) }
  }, [running])

  const refresh = useCallback(async () => {
    setStarting(true)
    setNotice(null)
    setError(null)
    try {
      const { started, report } = await refreshProgressReport()
      if (started) setStatus(current => ({ ...current, running: report, failed: null }))
      else setNotice('No new practice since this report, so it is already up to date.')
    } catch (failure) {
      if (failure.status === 409) {
        // Another tab or click already started one: follow it.
        try { setStatus(await getProgressStatus()) } catch { setError('A report is already being generated.') }
      } else {
        setError(failure.message || 'The report could not be started.')
      }
    } finally {
      setStarting(false)
    }
  }, [])

  return { ...status, error, notice, starting, refresh }
}
