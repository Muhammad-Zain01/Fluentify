import { request } from '../../lib/apiClient'

export function getDashboardCredits(options = {}) {
  return request('/api/dashboard/openrouter-credits', options)
}
