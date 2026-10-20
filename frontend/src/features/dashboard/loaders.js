import { getDashboard } from './api'

export function dashboardLoader({ request }) {
  return getDashboard({}, { signal: request.signal })
}
