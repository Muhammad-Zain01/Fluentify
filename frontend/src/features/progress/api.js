import { ApiError, request } from '../../lib/apiClient'

async function requestProgress(path, options) {
  try {
    return await request(`/api/progress${path}`, options)
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      throw new ApiError('The progress API is unavailable. Restart the backend to load the latest routes.', 404)
    }
    throw error
  }
}

/** `{ latest, running, failed }`: the report to show, the one generating, and a failed last attempt. */
export function getProgressStatus(options = {}) {
  return requestProgress('/reports/latest', options)
}

/** `{ started, report }`; `started` is false when nothing new was said since the latest report. */
export function refreshProgressReport() {
  return requestProgress('/reports', { method: 'POST' })
}

export function listProgressReports(limit = 12, options = {}) {
  return requestProgress(`/reports?limit=${limit}`, options)
}
