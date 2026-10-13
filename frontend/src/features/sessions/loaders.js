import { isSessionId } from '../../app/paths'
import { listSessions } from './api'

export function sessionsLoader({ request }) {
  return listSessions({ signal: request.signal })
}

export async function overviewLoader(args) {
  const sessions = await sessionsLoader(args)
  return { sessions, asOf: new Date().toISOString() }
}

// The design preview should be available without the sessions backend.
export function dashboardLoader() {
  return { asOf: new Date().toISOString() }
}

// A local title/ID filter must not fetch the same 50 records on every keypress.
// Normal navigation, explicit revalidation and other URL changes still reload.
export function shouldRevalidateSessions({ currentUrl, nextUrl, defaultShouldRevalidate }) {
  const current = new URL(currentUrl)
  const next = new URL(nextUrl)
  const queryChanged = current.searchParams.get('q') !== next.searchParams.get('q')
  current.searchParams.delete('q')
  next.searchParams.delete('q')
  if (queryChanged && current.href === next.href) return false
  return defaultShouldRevalidate
}

export function practiceLoader({ params }) {
  if (!isSessionId(params.sessionId)) throw new Response('Session not found', { status: 404 })
  // The existing list API only returns recent sessions. It cannot validate all
  // durable IDs; the voice handshake checks existence/status when connecting.
  // Visiting a URL must never create a session as a side effect.
  return { id: params.sessionId }
}
