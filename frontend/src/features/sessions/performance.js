// Live session performance from the backend evaluator. The backend stores
// { current, previous } snapshots; score changes are derived here, never stored.
export const PERFORMANCE_EVERY = 5
export const PERFORMANCE_WINDOW = 10

export const performanceMetrics = [
  { key: 'grammar', title: 'Grammar', tone: 'primary' },
  { key: 'vocabulary', title: 'Vocabulary', tone: 'purple' },
  { key: 'fluency', title: 'Fluency', tone: 'warning' },
]

export function metricScore(performance, key) {
  const value = performance?.current?.scores?.[key]
  return Number.isFinite(value) ? value : null
}

export function metricChange(performance, key) {
  const current = metricScore(performance, key)
  const previous = performance?.previous?.scores?.[key]
  if (current == null || !Number.isFinite(previous)) return null
  const delta = current - previous
  return { delta, direction: delta > 0 ? 'up' : delta < 0 ? 'down' : 'same' }
}

export function mistakesFor(performance, key) {
  return (performance?.current?.mistakes || []).filter(mistake => mistake.category === key)
}

export function learnerMessageCount(messages = []) {
  return messages.filter(message => message.role === 'user').length
}
