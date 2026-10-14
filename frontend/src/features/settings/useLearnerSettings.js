import { useEffect, useSyncExternalStore } from 'react'
import { getLearnerSettings, saveLearnerSettings } from './api'
import { createLearnerSettingsStore } from './learnerSettingsStore'

const store = createLearnerSettingsStore({ get: getLearnerSettings, patch: saveLearnerSettings })

/** Read durable settings on navigation and when returning from another browser tab. */
export function useLearnerSettings() {
  const state = useSyncExternalStore(store.subscribe, store.getSnapshot)
  useEffect(() => {
    void store.load()
    const refresh = () => { void store.load() }
    window.addEventListener('focus', refresh)
    return () => window.removeEventListener('focus', refresh)
  }, [])
  return { ...state, save: store.save, retry: store.load }
}
