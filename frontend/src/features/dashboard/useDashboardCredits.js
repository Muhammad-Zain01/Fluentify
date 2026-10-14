import { useCallback, useEffect, useState } from 'react'
import { getDashboardCredits } from './api'

export function useDashboardCredits() {
  const [credits, setCredits] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    getDashboardCredits({ signal: controller.signal })
      .then(payload => {
        if (!active) return
        const remaining = Number(payload?.creditsRemaining)
        const used = Number(payload?.creditsUsed)
        if (!Number.isFinite(remaining) || remaining < 0 || !Number.isFinite(used) || used < 0) {
          throw new Error('The dashboard returned invalid credit data.')
        }
        setCredits({
          remaining,
          used,
        })
      })
      .catch(nextError => {
        if (!active) return
        setError(nextError)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
      controller.abort()
    }
  }, [reloadKey])

  const retry = useCallback(() => {
    setLoading(true)
    setError(null)
    setReloadKey(value => value + 1)
  }, [])
  return { credits, loading, error, retry }
}
