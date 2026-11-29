export const API_URL = (import.meta.env?.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '')

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

const jsonHeaders = body => (body ? { 'Content-Type': 'application/json' } : {})

/** The backend's own error message when it sent one. */
async function errorDetail(response, fallback) {
  try {
    const payload = await response.json()
    return typeof payload.detail === 'string' ? payload.detail : fallback
  } catch {
    return fallback // The backend or a proxy may return a non-JSON error.
  }
}

export async function request(path, options = {}) {
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: { ...jsonHeaders(options.body), ...options.headers },
  })
  if (!response.ok) throw new ApiError(await errorDetail(response, 'The request could not be completed.'), response.status)
  return response.status === 204 ? null : response.json()
}

/** Turns a failed connection into a message a learner can act on; other errors pass through. */
export function explainOffline(error) {
  if (error instanceof ApiError || error?.name === 'AbortError') throw error
  throw new ApiError('The backend can’t be reached. Check that it is running.', 0)
}

/** POSTs JSON and returns the audio in the answer. */
export async function requestAudio(path, body, { signal, failure = 'The audio could not be created.' } = {}) {
  const json = JSON.stringify(body)
  const response = await fetch(`${API_URL}${path}`, { method: 'POST', headers: jsonHeaders(json), body: json, signal }).catch(explainOffline)
  if (!response.ok) throw new ApiError(await errorDetail(response, failure), response.status)
  return response.blob()
}

/**
 * Requests for one feature's routes under `base`. A 404 means an outdated backend,
 * unless `isRecordPath` says the path names one record that may simply be gone.
 */
export function featureRequest(base, name, isRecordPath = () => false) {
  return async (path, options) => {
    try {
      return await request(`${base}${path}`, options)
    } catch (error) {
      if (error instanceof ApiError && error.status === 404 && !isRecordPath(path)) {
        throw new ApiError(`The ${name} API is unavailable. Restart the backend to load the latest routes.`, 404)
      }
      throw error
    }
  }
}
