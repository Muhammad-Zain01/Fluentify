import { request } from '../../lib/apiClient'

/** The learner's IANA time zone, so the backend counts days, streaks and "today" on their calendar. */
export function localTimeZone() {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  } catch {
    return 'UTC'
  }
}

/** Every dashboard section in one request: practice, level, lessons, vocabulary, mistakes and credits. */
export function getDashboard({ weeks = 8, timeZone = localTimeZone() } = {}, options = {}) {
  const query = new URLSearchParams({ tz: timeZone, weeks: String(weeks) })
  return request(`/api/dashboard?${query}`, options)
}
