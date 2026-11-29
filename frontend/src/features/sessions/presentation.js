import { clockTime, fullDate } from '../../lib/dates.js'

export function sessionDate(value) {
  if (!value) return null
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

export function formatSessionDate(value) {
  const date = sessionDate(value)
  return date ? { date: fullDate.format(date), time: clockTime.format(date) } : { date: 'Not available', time: '' }
}

export function formatDuration(seconds) {
  if (seconds == null || !Number.isFinite(seconds) || seconds < 0) return 'Not recorded'
  if (seconds < 60) return `${Math.floor(seconds)} sec`
  const minutes = Math.floor(seconds / 60)
  const remainder = Math.floor(seconds % 60)
  return `${minutes} min${remainder ? ` ${remainder} sec` : ''}`
}

export function sessionTitle(session) {
  return session.title?.trim() || 'Untitled session'
}

export function filterSessions(sessions, { query = '', range = null, type = 'all' } = {}) {
  const search = query.trim().toLocaleLowerCase()
  return sessions.filter(session => {
    if (type === 'lessons' && !session.lesson_id) return false
    if (type === 'sessions' && session.lesson_id) return false
    if (search && !`${sessionTitle(session)} ${session.summary ?? ''} ${session.id}`.toLocaleLowerCase().includes(search)) return false
    if (range?.[0] && range?.[1]) {
      const date = sessionDate(session.created_at)
      if (!date || date < range[0] || date > range[1]) return false
    }
    return true
  })
}

export function summarizeSessions(sessions, now = new Date()) {
  const weekStart = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  weekStart.setDate(weekStart.getDate() - (weekStart.getDay() + 6) % 7)
  return {
    total: sessions.length,
    messages: sessions.reduce((total, session) => total + (session.message_count || 0), 0),
    thisWeek: sessions.filter(session => {
      const date = sessionDate(session.created_at)
      return date && date >= weekStart && date <= now
    }).length,
  }
}
