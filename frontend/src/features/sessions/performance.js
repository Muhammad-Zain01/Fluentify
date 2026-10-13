// Live session performance from the backend evaluator. The backend stores
// { current, previous } snapshots; score changes are derived here, never stored.
// Fallbacks only; the backend sends its configured cadence in session.ready.
export const DEFAULT_CADENCE = { every: 5, window: 10 }

export function performanceCadence(cadence) {
  const every = Number.isInteger(cadence?.every) && cadence.every > 0 ? cadence.every : DEFAULT_CADENCE.every
  const window = Number.isInteger(cadence?.window) && cadence.window > 0 ? cadence.window : DEFAULT_CADENCE.window
  return { every, window }
}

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
