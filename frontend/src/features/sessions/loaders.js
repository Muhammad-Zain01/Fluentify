import { isSessionId } from '../../app/paths'
import { listSessions } from './api'

export function sessionsLoader({ request }) {
  return listSessions({ signal: request.signal })
}

export function practiceLoader({ params }) {
  if (!isSessionId(params.sessionId)) throw new Response('Session not found', { status: 404 })
  // The existing list API only returns recent sessions. It cannot validate all
  // durable IDs; the voice handshake checks existence/status when connecting.
  // Visiting a URL must never create a session as a side effect.
  return { id: params.sessionId }
}
