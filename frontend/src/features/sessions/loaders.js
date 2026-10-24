import { replace } from 'react-router'
import { isSessionId, paths } from '../../app/paths'
import { ApiError } from '../../lib/apiClient'
import { getSession, listSessions } from './api'

export function sessionsLoader({ request }) {
  return listSessions({ signal: request.signal })
}

export async function overviewLoader(args) {
  const sessions = await sessionsLoader(args)
  return { sessions, asOf: new Date().toISOString() }
}

// Local search and type filters reuse the same 50 records.
// Normal navigation, explicit revalidation and other URL changes still reload.
export function shouldRevalidateSessions({ currentUrl, nextUrl, defaultShouldRevalidate }) {
  const current = new URL(currentUrl)
  const next = new URL(nextUrl)
  const filtersChanged = ['q', 'type'].some(key => current.searchParams.get(key) !== next.searchParams.get(key))
  for (const key of ['q', 'type']) {
    current.searchParams.delete(key)
    next.searchParams.delete(key)
  }
  if (filtersChanged && current.href === next.href) return false
  return defaultShouldRevalidate
}

export async function practiceLoader({ params, request }) {
  if (!isSessionId(params.sessionId)) throw new Response('Session not found', { status: 404 })
  try {
    // Resolve the durable session, including lessons outside the recent list.
    // Replace old/general links before mounting the ordinary chat or its socket.
    const session = await getSession(params.sessionId, { signal: request.signal })
    if (session.lesson_id) return replace(paths.session(session))
    return { id: session.id }
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) throw new Response('Session not found', { status: 404 })
    throw error
  }
}
