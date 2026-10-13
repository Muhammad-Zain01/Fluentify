const dateFormat = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
const timeFormat = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' })

export function sessionDate(value) {
  if (!value) return null
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

export function formatSessionDate(value) {
  const date = sessionDate(value)
  return date ? { date: dateFormat.format(date), time: timeFormat.format(date) } : { date: 'Not available', time: '' }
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

export function filterSessions(sessions, { query = '', status = 'all', range = null } = {}) {
  const search = query.trim().toLocaleLowerCase()
  return sessions.filter(session => {
    if (status !== 'all' && session.status !== status) return false
    if (search && !`${sessionTitle(session)} ${session.id}`.toLocaleLowerCase().includes(search)) return false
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
    active: sessions.filter(session => session.status === 'active').length,
    completed: sessions.filter(session => session.status === 'completed').length,
    messages: sessions.reduce((total, session) => total + (session.message_count || 0), 0),
    thisWeek: sessions.filter(session => {
      const date = sessionDate(session.created_at)
      return date && date >= weekStart && date <= now
    }).length,
  }
}

export function weeklyActivity(sessions, now = new Date()) {
  return Array.from({ length: 7 }, (_, index) => {
    const start = new Date(now.getFullYear(), now.getMonth(), now.getDate())
    start.setDate(start.getDate() - 6 + index)
    const end = new Date(start)
    end.setDate(end.getDate() + 1)
    return {
      key: start.getTime(),
      label: start.toLocaleDateString(undefined, { weekday: 'short' }),
      date: dateFormat.format(start),
      count: sessions.filter(session => {
        const date = sessionDate(session.created_at)
        return date && date >= start && date < end && date <= now
      }).length,
    }
  })
}
