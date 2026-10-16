export const paths = {
  dashboard: '/dashboard',
  sessions: '/sessions',
  vocabulary: '/vocabulary',
  personal: '/personal',
  memory: '/memory',
  settings: '/settings',
  practice: sessionId => `/sessions/${encodeURIComponent(sessionId)}`,
}

export function isSessionId(value) {
  return /^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}$/i.test(value || '')
}
