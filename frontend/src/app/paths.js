export const paths = {
  dashboard: '/dashboard',
  sessions: '/sessions',
  lessons: '/lessons',
  vocabulary: '/vocabulary',
  personal: '/personal',
  memory: '/memory',
  settings: '/settings',
  practice: sessionId => `/sessions/${encodeURIComponent(sessionId)}`,
  lesson: (lessonId, sessionId) => `/lessons/${encodeURIComponent(lessonId)}/${encodeURIComponent(sessionId)}`,
  session: session => session.lesson_id ? paths.lesson(session.lesson_id, session.id) : paths.practice(session.id),
}

export function isSessionId(value) {
  return /^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}$/i.test(value || '')
}
