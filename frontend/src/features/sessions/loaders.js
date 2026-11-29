import { replace } from 'react-router'
import { isSessionId, paths } from '../../app/paths'
import { ApiError } from '../../lib/apiClient'
import { ignoringSearchParams } from '../../lib/revalidation.js'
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
export const shouldRevalidateSessions = ignoringSearchParams(['q', 'type'])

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
