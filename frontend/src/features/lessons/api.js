import { request } from '../../lib/apiClient'
import { localToday } from './presentation'

const json = body => ({ method: 'POST', body: JSON.stringify(body) })

export function listLessons(options = {}) {
  return request(`/api/lessons?today=${localToday()}`, options)
}

export function deleteLesson(lessonId, options = {}) {
  return request(`/api/lessons/${encodeURIComponent(lessonId)}`, { ...options, method: 'DELETE' })
}

/** A personal lesson written from library lessons and the learner's own mistakes. */
export function generateLesson({ lessonIds, minutes, situation, intensity }, options = {}) {
  return request('/api/lessons/generate', { ...options, ...json({ lesson_ids: lessonIds, minutes, situation, intensity }) })
}

/** Creates the lesson's conversation; returns its `session_id`. */
export function startAttempt(lessonId, { kind = 'lesson', planItemId = null } = {}, options = {}) {
  return request(`/api/lessons/${encodeURIComponent(lessonId)}/attempts`, { ...options, ...json({ kind, plan_item_id: planItemId }) })
}

export function attemptForSession(sessionId, options = {}) {
  return request(`/api/lesson-attempts/by-session/${encodeURIComponent(sessionId)}`, options)
}

export function leaveAttempt(sessionId, options = {}) {
  return request(`/api/lesson-attempts/by-session/${encodeURIComponent(sessionId)}/leave`, { ...options, method: 'POST' })
}

export function currentPlan(options = {}) {
  return request(`/api/study-plans/current?today=${localToday()}`, options)
}

export function buildPlan({ perDay }, options = {}) {
  return request('/api/study-plans', { ...options, ...json({ per_day: perDay, start_date: localToday() }) })
}

export function updatePlanItem(itemId, status, options = {}) {
  return request(`/api/study-plans/current/items/${encodeURIComponent(itemId)}`, { ...options, method: 'PATCH', body: JSON.stringify({ status }) })
}
