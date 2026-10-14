import { DAILY_GOAL_OPTIONS, DIFFICULTY_OPTIONS } from './preferences.js'

function learnerSettings(payload) {
  if (typeof payload?.fullName !== 'string' || payload.fullName.length > 60
    || !DAILY_GOAL_OPTIONS.some(option => option.value === payload.dailyGoal)
    || !DIFFICULTY_OPTIONS.some(option => option.value === payload.difficulty)) {
    throw new Error('Saved learning settings could not be read. Please retry.')
  }
  return Object.freeze({ fullName: payload.fullName, dailyGoal: payload.dailyGoal, difficulty: payload.difficulty })
}

/** Shared server settings; serialize requests so older saves cannot replace newer choices. */
export function createLearnerSettingsStore({ get, patch }) {
  let state = { settings: null, loading: false, saving: false, error: null }
  let queue = Promise.resolve()
  let loading = null
  let saves = 0
  const listeners = new Set()

  function publish(changes) {
    state = { ...state, ...changes }
    listeners.forEach(listener => listener())
  }

  function enqueue(operation) {
    const result = queue.then(operation)
    queue = result.catch(() => {})
    return result
  }

  function load() {
    if (loading) return loading
    publish({ loading: true, error: null })
    loading = enqueue(async () => {
      try {
        publish({ settings: learnerSettings(await get()) })
        return true
      } catch (error) {
        publish({ error: error.message || 'Learning settings could not be loaded.' })
        return false
      } finally {
        loading = null
        publish({ loading: false })
      }
    })
    return loading
  }

  function save(changes) {
    // Never include device preferences or other fields in an autosave.
    const fields = Object.fromEntries(Object.entries(changes).filter(([key]) => ['fullName', 'dailyGoal', 'difficulty'].includes(key)))
    if ('fullName' in fields) fields.fullName = fields.fullName.trim()
    saves += 1
    publish({ saving: true, error: null })
    return enqueue(async () => {
      try {
        publish({ settings: learnerSettings(await patch(fields)), error: null })
        return true
      } catch (error) {
        publish({ error: error.message || 'Learning settings could not be saved.' })
        return false
      } finally {
        saves -= 1
        publish({ saving: saves > 0 })
      }
    })
  }

  return {
    getSnapshot: () => state,
    subscribe: listener => { listeners.add(listener); return () => listeners.delete(listener) },
    load,
    save,
  }
}
