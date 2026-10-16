import { useCallback, useEffect, useState } from 'react'
import { listVocabulary } from './api'

// The session panel's Practising tab lists up to this many; the rest are on the Vocabulary page.
export const SESSION_VOCABULARY_LIMIT = 100

// Active items for the session panel. Reloads when the tab regains focus, so
// changes made on the Vocabulary page in another tab show up without a refresh.
export function useActiveVocabulary() {
  const [state, setState] = useState({ items: [], total: 0, loading: true, error: '' })

  const load = useCallback(async signal => {
    try {
      const page = await listVocabulary({ status: 'active', pageSize: SESSION_VOCABULARY_LIMIT, sort: 'updated_at' }, { signal })
      setState({ items: page.items, total: page.total, loading: false, error: '' })
    } catch (error) {
      if (!signal?.aborted) setState(current => ({ ...current, loading: false, error: error.message || 'Your vocabulary could not be loaded.' }))
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    // State is only set after the awaited request; this effect syncs with the API.
    // oxlint-disable-next-line react/set-state-in-effect
    void load(controller.signal)
    const refresh = () => { if (document.visibilityState === 'visible') void load(controller.signal) }
    document.addEventListener('visibilitychange', refresh)
    return () => {
      controller.abort()
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [load])

  // Reload after the learner changes which words they practise.
  const reload = useCallback(() => load(), [load])
  return { ...state, reload }
}
