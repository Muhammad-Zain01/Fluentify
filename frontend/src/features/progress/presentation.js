// How weekly progress reports are described on the Personal page. The backend
// decides every number (level, progress, scores); this only formats them.

export const CEFR_SCALE = [
  { code: 'A1', name: 'Beginner' },
  { code: 'A2', name: 'Elementary' },
  { code: 'B1', name: 'Intermediate' },
  { code: 'B2', name: 'Upper intermediate' },
  { code: 'C1', name: 'Advanced' },
  { code: 'C2', name: 'Proficient' },
]

// Matches backend MIN_LEARNER_MESSAGES / MIN_LEARNER_WORDS in app/domain/progress.py.
export const MIN_REPORT_MESSAGES = 20
export const MIN_REPORT_WORDS = 300

const dayFormat = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' })
const timeFormat = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' })

function validDate(value) {
  const date = value ? new Date(value) : null
  return date && !Number.isNaN(date.getTime()) ? date : null
}

/** "Oct 8 – Oct 15", the 7 days a report covers. */
export function reportPeriod(report) {
  const start = validDate(report?.period_start)
  const end = validDate(report?.period_end)
  return start && end ? `${dayFormat.format(start)} – ${dayFormat.format(end)}` : ''
}

/** "just now", "5 min ago", "3 h ago", "2 days ago". */
export function timeAgo(value, now = new Date()) {
  const date = validDate(value)
  if (!date) return ''
  const minutes = Math.max(0, Math.round((now - date) / 60000))
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${minutes} min ago`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours} h ago`
  const days = Math.round(hours / 24)
  return `${days} ${days === 1 ? 'day' : 'days'} ago`
}

/** One line under the page title describing the shown report. */
export function reportCoverage(report, now = new Date()) {
  if (!report) return ''
  const sessions = `${report.session_count} ${report.session_count === 1 ? 'session' : 'sessions'}`
  return `${reportPeriod(report)} · ${sessions} · updated ${timeAgo(report.completed_at, now)}`
}

/** Why an insufficient report has no scores, with what is still needed. */
export function insufficientReason(report) {
  const messages = Math.max(0, MIN_REPORT_MESSAGES - (report?.learner_messages ?? 0))
  const words = Math.max(0, MIN_REPORT_WORDS - (report?.learner_words ?? 0))
  const needs = [messages && `${messages} more ${messages === 1 ? 'message' : 'messages'}`, words && `${words} more words`].filter(Boolean)
  return `Not enough practice in the last 7 days for a reliable report${needs.length ? ` — about ${needs.join(' and ')} needed` : ''}.`
}

/** Chart points from completed reports (newest first from the API), oldest first; same-day reports get a time. */
export function historyPoints(reports) {
  const points = [...reports]
    .filter(report => report.level)
    .reverse()
    .map(report => ({
      date: report.completed_at,
      label: dayFormat.format(new Date(report.completed_at)),
      value: report.level.value,
      level: report.level.code,
    }))
  const repeated = new Set(points.filter((point, index) => points.findIndex(other => other.label === point.label) !== index).map(point => point.label))
  return points.map(point => (repeated.has(point.label) ? { ...point, label: `${point.label}, ${timeFormat.format(new Date(point.date))}` } : point))
}

/** A CEFR decimal as a position a learner can read: 3.25 → "B1 · 25%" ("B1 25%" when `compact`). */
export function levelPosition(value, { compact = false } = {}) {
  if (!Number.isFinite(value)) return 'No evidence'
  const whole = Math.min(CEFR_SCALE.length, Math.max(1, Math.floor(value)))
  const percent = Math.min(99, Math.round((value - whole) * 100))
  return compact ? `${CEFR_SCALE[whole - 1].code}${percent ? ` ${percent}%` : ''}` : `${CEFR_SCALE[whole - 1].code} · ${percent}%`
}

/** Change between two CEFR decimals in points, where 100 points is one whole level; null when either is missing. */
export function levelChange(previous, latest) {
  return Number.isFinite(previous) && Number.isFinite(latest) ? Math.round((latest - previous) * 100) : null
}

/** A tight axis around the values, so small moves are visible: [3.22, 3.25] → { domain: [3.1, 3.4], ticks: [3.1, …, 3.4] }. */
export function zoomedLevelAxis(values) {
  const finite = values.filter(Number.isFinite)
  if (!finite.length) return { domain: [1, 7], ticks: [1, 2, 3, 4, 5, 6, 7] }
  let low = Math.max(1, Math.floor((Math.min(...finite) - 0.05) * 10) / 10)
  let high = Math.min(7, Math.ceil((Math.max(...finite) + 0.05) * 10) / 10)
  if (high - low < 0.3) high = Math.min(7, low + 0.3)
  const step = [0.1, 0.25, 0.5, 1].find(size => (high - low) / size <= 4) ?? 1
  low = Math.floor(low / step) * step
  high = Math.ceil(high / step) * step
  const ticks = Array.from({ length: Math.round((high - low) / step) + 1 }, (_, index) => Math.round((low + index * step) * 100) / 100)
  return { domain: [ticks[0], ticks.at(-1)], ticks }
}

/** What is left in the current level: "84% to B2" (with `named`, "84% to B2 Upper intermediate"). */
export function levelRemaining(level, { named = false } = {}) {
  if (!level) return ''
  if (!level.next_code) return 'Top level reached'
  return `${100 - level.progress}% to ${level.next_code}${named ? ` ${level.next_name}` : ''}`
}

const levelIndex = code => CEFR_SCALE.findIndex(step => step.code === code)

/**
 * What explains the overall level: skills below it (weakest first) and the
 * strongest skill. The overall level is the mean of the skill levels.
 */
export function skillInsights(skills, level) {
  const judged = (skills ?? []).filter(skill => skill.level && Number.isFinite(skill.cefr))
  if (!level || !judged.length) return { heldBack: [], strongest: null }
  const overall = levelIndex(level.code)
  const heldBack = judged.filter(skill => levelIndex(skill.level.code) < overall).sort((a, b) => a.cefr - b.cefr)
  const strongest = judged.reduce((best, skill) => (skill.cefr > best.cefr ? skill : best))
  return { heldBack, strongest: strongest.cefr > level.value ? strongest : null }
}

// How close a level is to complete, from red (just started) to green (nearly there).
export const PROGRESS_BANDS = [
  { band: 'low', below: 25 },
  { band: 'building', below: 50 },
  { band: 'good', below: 75 },
  { band: 'near', below: Infinity },
]

/** The colour band for a percent through a level; a passed level is `near` (complete). */
export function progressBand(percent) {
  const value = Number.isFinite(percent) ? percent : 0
  return PROGRESS_BANDS.find(item => value < item.below).band
}

/** The CEFR code for a decimal: 3.22 → "B1". */
export function cefrCode(value) {
  if (!Number.isFinite(value)) return null
  return CEFR_SCALE[Math.min(CEFR_SCALE.length, Math.max(1, Math.floor(value))) - 1].code
}

/**
 * The overall level and every skill in the latest two scored reports (the API
 * lists newest first), or null when there are fewer than two to compare.
 */
export function reportComparison(reports) {
  const [latest, previous] = (reports ?? []).filter(report => report.level)
  if (!latest || !previous) return null
  const before = Object.fromEntries(previous.skills.map(skill => [skill.key, skill.cefr]))
  const rows = [
    { key: 'overall', label: 'Overall', previous: previous.level.value, latest: latest.level.value },
    ...latest.skills.map(skill => ({ key: skill.key, label: skill.label, previous: before[skill.key] ?? null, latest: skill.cefr ?? null })),
  ]
  return { latest, previous, rows }
}

/** The whole-level range the comparison needs, e.g. [2, 4] for values 2.96–3.72 (A2 to B2). */
export function levelRange(rows) {
  const values = rows.flatMap(row => [row.previous, row.latest]).filter(Number.isFinite)
  if (!values.length) return [1, 7]
  const low = Math.max(1, Math.floor(Math.min(...values)))
  const high = Math.min(7, Math.floor(Math.max(...values)) + 1)
  return [low, Math.max(high, low + 1)]
}

/** Signed change label for a skill: "+3", "−2", "±0", or "" without a previous report. */
export function changeLabel(change) {
  if (change == null) return ''
  if (change === 0) return '±0'
  return change > 0 ? `+${change}` : `−${Math.abs(change)}`
}
