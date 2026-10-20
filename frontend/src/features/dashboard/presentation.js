// How the dashboard describes the learner's stored practice. The backend
// (`/api/dashboard`) counts everything; this only formats and slices it.

export const PRACTICE_KINDS = [
  { key: 'conversation', label: 'Conversations' },
  { key: 'lesson', label: 'Lessons' },
  { key: 'review', label: 'Reviews' },
]

const dayFormat = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' })

export function toMinutes(seconds) {
  return Math.round((Number.isFinite(seconds) ? Math.max(0, seconds) : 0) / 60)
}

/** "45 min", "2h 5m", "3h". */
export function durationLabel(seconds) {
  const minutes = toMinutes(seconds)
  if (minutes < 60) return `${minutes} min`
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  return rest ? `${hours}h ${rest}m` : `${hours}h`
}

/** Change between two amounts as a trend tag, or null when there is nothing to compare. */
export function trend(current, previous, format = String) {
  if (!Number.isFinite(current) || !Number.isFinite(previous) || (current === 0 && previous === 0)) return null
  const change = current - previous
  if (change === 0) return { label: 'Same', direction: 'flat' }
  return { label: `${change > 0 ? '+' : '−'}${format(Math.abs(change))}`, direction: change > 0 ? 'up' : 'down' }
}

/** A local calendar date from "YYYY-MM-DD" without shifting it through UTC. */
export function calendarDate(isoDate) {
  const [year, month, day] = isoDate.split('-').map(Number)
  return new Date(year, month - 1, day)
}

/** The last `weeks` weeks of daily practice in minutes per kind, oldest first, for the activity chart. */
export function activityRows(days, weeks) {
  return days.slice(-weeks * 7).map(day => ({
    date: day.date,
    label: dayFormat.format(calendarDate(day.date)),
    ...Object.fromEntries(PRACTICE_KINDS.map(kind => [kind.key, toMinutes(day[kind.key])])),
  }))
}

/** Practice time per kind across `days` (seconds per kind), as donut sectors with whole percentages. */
export function practiceMix(days) {
  const seconds = Object.fromEntries(PRACTICE_KINDS.map(kind => [kind.key, days.reduce((sum, day) => sum + (day[kind.key] || 0), 0)]))
  const total = Object.values(seconds).reduce((sum, value) => sum + value, 0)
  return {
    total,
    sectors: PRACTICE_KINDS.map(kind => ({
      key: kind.key,
      name: kind.label,
      value: total ? Math.round((seconds[kind.key] / total) * 100) : 0,
      count: durationLabel(seconds[kind.key]),
    })),
  }
}

/** The overall level change since the previous report, in tenths of a CEFR band. */
export function levelTrend(level) {
  if (!level?.previous) return null
  return trend(Math.round(level.current.value * 10), Math.round(level.previous.value * 10), value => (value / 10).toFixed(1))
}

export function greeting(name) {
  const shown = name?.trim()
  return shown ? `Welcome back, ${shown} 👋` : 'Welcome back 👋'
}

export function sessionKindLabel(kind) {
  return { conversation: 'Conversation', lesson: 'Lesson', review: 'Review' }[kind] || 'Conversation'
}
