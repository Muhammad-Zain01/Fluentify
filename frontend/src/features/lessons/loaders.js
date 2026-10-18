import { isSessionId } from '../../app/paths'
import { ApiError } from '../../lib/apiClient'
import { attemptForSession, currentPlan, listLessons } from './api'

/** Lessons with progress, the learner's needs, and the active 30-day plan. */
export async function lessonsLoader({ request }) {
  const [overview, plan] = await Promise.all([
    listLessons({ signal: request.signal }),
    currentPlan({ signal: request.signal }).then(value => ({ plan: value.plan, planError: null }), error => {
      if (request.signal.aborted) throw error
      return { plan: null, planError: error.message || 'Your plan could not be loaded.' }
    }),
  ])
  return { ...overview, ...plan }
}

/** Filters and search live in the URL; changing them must not refetch lessons. Explicit revalidation still does. */
export function shouldRevalidateLessons({ currentUrl, nextUrl, defaultShouldRevalidate }) {
  const current = new URL(currentUrl)
  const next = new URL(nextUrl)
  return current.pathname === next.pathname && current.search !== next.search ? false : defaultShouldRevalidate
}

/** The lesson behind a lesson conversation, with its latest state. */
export async function lessonSessionLoader({ params, request }) {
  if (!isSessionId(params.sessionId)) throw new Response('Lesson not found', { status: 404 })
  try {
    const value = await attemptForSession(params.sessionId, { signal: request.signal })
    if (value.lesson.id !== params.lessonId) throw new Response('Lesson not found', { status: 404 })
    return { ...value, sessionId: params.sessionId }
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) throw new Response('Lesson not found', { status: 404 })
    throw error
  }
}
