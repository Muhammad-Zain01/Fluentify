import { featureRequest } from '../../lib/apiClient'

const requestProgress = featureRequest('/api/progress', 'progress')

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
