import { ApiError, request } from '../../lib/apiClient'

async function requestSessions(options) {
  try {
    return await request('/api/voice/sessions', options)
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      throw new ApiError('The sessions API is unavailable. Restart the backend to load the latest routes.', 404)
    }
    throw error
  }
}

export function createSession(title = null, options = {}) {
  return requestSessions({ ...options, method: 'POST', body: JSON.stringify({ title }) })
}

export function listSessions(options = {}) {
  return requestSessions(options)
}

// A 404 here means this conversation is missing, not that the routes are unavailable.
const sessionPath = sessionId => `/api/voice/sessions/${encodeURIComponent(sessionId)}`

export function getSession(sessionId, options = {}) {
  return request(sessionPath(sessionId), options)
}

export function renameSession(sessionId, title, options = {}) {
  return request(sessionPath(sessionId), { ...options, method: 'PATCH', body: JSON.stringify({ title }) })
}

export function regenerateSessionTitle(sessionId, options = {}) {
  return request(`${sessionPath(sessionId)}/title`, { ...options, method: 'POST' })
}

export function deleteSession(sessionId, options = {}) {
  return request(sessionPath(sessionId), { ...options, method: 'DELETE' })
}
