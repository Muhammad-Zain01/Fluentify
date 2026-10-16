// Labels and grouping for the learner's memory. The backend owns the values
// (app/domain/memory.py and app/domain/mistakes.py); these only describe them.

export const MEMORY_SECTIONS = [
  { kind: 'fact', title: 'About you', short: 'Facts', tone: 'primary', empty: 'Facts you mention, like your work, city or interests.' },
  { kind: 'goal', title: 'Goals', short: 'Goals', tone: 'success', empty: 'What you want to get better at or prepare for.' },
  { kind: 'preference', title: 'How you like to learn', short: 'Preferences', tone: 'purple', empty: 'How you prefer to be taught or corrected.' },
  { kind: 'event', title: 'Coming up', short: 'Plans', tone: 'warning', empty: 'Plans and events you mention, like an interview.' },
]

export const MISTAKE_CATEGORIES = [
  { value: 'grammar', label: 'Grammar', tone: 'success' },
  { value: 'vocabulary', label: 'Vocabulary', tone: 'purple' },
  { value: 'fluency', label: 'Fluency', tone: 'primary' },
]

export const STATUS_LABELS = { active: 'Active', completed: 'Completed', past: 'Past' }

const dateFormat = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', year: 'numeric' })

export function formatMemoryDate(value) {
  if (!value) return ''
  // Plain dates (YYYY-MM-DD) are calendar days, not instants: read them as local dates.
  const date = /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(`${value}T00:00:00`) : new Date(value)
  return Number.isNaN(date.getTime()) ? '' : dateFormat.format(date)
}

/** A local calendar day as YYYY-MM-DD, comparable with stored event dates. */
export function localDay(date = new Date()) {
  const pad = value => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

/** Memories by section, most recently confirmed first; events by date, past ones last. */
export function groupMemories(items, today = new Date()) {
  const day = localDay(today)
  return MEMORY_SECTIONS.map(section => {
    const rows = items.filter(item => item.kind === section.kind)
    rows.sort(section.kind === 'event'
      ? (a, b) => isPast(a, day) - isPast(b, day) || (a.event_date || '9999').localeCompare(b.event_date || '9999')
      : (a, b) => b.last_confirmed_at.localeCompare(a.last_confirmed_at))
    return { ...section, items: rows }
  })
}

export function isPast(item, day = localDay()) {
  return item.status === 'past' || (item.kind === 'event' && Boolean(item.event_date) && item.event_date < day)
}

export function categoryInfo(value) {
  return MISTAKE_CATEGORIES.find(category => category.value === value) || { value, label: value, tone: 'neutral' }
}

export function timesLabel(count) {
  return count === 1 ? 'Once' : `${count} times`
}

/** Mistake groups filtered by category and sorted by count or by when they were last seen. */
export function arrangeMistakes(groups, { category = 'all', sort = 'frequent' } = {}) {
  const byRecent = (a, b) => b.last_seen_at.localeCompare(a.last_seen_at)
  const byCount = (a, b) => b.occurrence_count - a.occurrence_count
  return groups
    .filter(group => category === 'all' || group.category === category)
    .sort((a, b) => sort === 'recent' ? byRecent(a, b) || byCount(a, b) : byCount(a, b) || byRecent(a, b))
}

/** Only the fields that changed, in the shape PATCH /api/memories/personal/{id} accepts. */
export function memoryChanges(item, values) {
  const next = {
    label: values.label?.trim(),
    value: values.value?.trim(),
    status: values.status,
    event_date: values.event_date || null,
  }
  return Object.fromEntries(Object.entries(next).filter(([key, value]) => value !== undefined && value !== item[key]))
}

/** Memories of one kind ('all' for every kind) whose name, content or quote contains the query. */
export function filterMemories(items, { kind = 'all', query = '' } = {}) {
  const needle = query.trim().toLowerCase()
  return items.filter(item => (kind === 'all' || item.kind === kind)
    && (!needle || [item.label, item.value, item.evidence].some(text => text?.toLowerCase().includes(needle))))
}

const WEEK_MS = 7 * 24 * 60 * 60 * 1000

/** Totals for the Memory page: personal memories by kind, mistake groups by category, and recent additions. */
export function memoryStats(memories, groups, now = new Date()) {
  const since = now.getTime() - WEEK_MS
  const isNew = value => Boolean(value) && Date.parse(value) >= since
  const kinds = MEMORY_SECTIONS.map(({ kind, short, tone }) => ({
    key: kind, label: short, tone, count: memories.filter(item => item.kind === kind).length,
  }))
  const categories = MISTAKE_CATEGORIES.map(({ value, label, tone }) => {
    const rows = groups.filter(group => group.category === value)
    return { key: value, label, tone, count: rows.length, occurrences: rows.reduce((sum, group) => sum + group.occurrence_count, 0) }
  })
  const updates = [...memories.map(item => item.last_confirmed_at), ...groups.map(group => group.last_seen_at)].filter(Boolean).sort()
  return {
    total: memories.length + groups.length,
    personal: memories.length,
    mistakes: groups.length,
    occurrences: groups.reduce((sum, group) => sum + group.occurrence_count, 0),
    newThisWeek: memories.filter(item => isNew(item.created_at)).length + groups.filter(group => isNew(group.first_seen_at)).length,
    lastUpdated: updates.at(-1) ?? null,
    kinds,
    categories,
  }
}
