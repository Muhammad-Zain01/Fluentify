import { listMistakeGroups, listPersonalMemories } from './api'

/** Each list loads on its own: one failing still shows the other, with its error. */
export async function memoryLoader({ request }) {
  const settle = promise => promise.then(page => ({ page, error: null }), error => ({ page: null, error: error.message || 'Could not load this list.' }))
  const [personal, mistakes] = await Promise.all([
    settle(listPersonalMemories({ signal: request.signal })),
    settle(listMistakeGroups({ signal: request.signal })),
  ])
  return { personal, mistakes }
}

/** Switching tabs only changes `?tab=`; it must not reload both lists. */
export function shouldRevalidateMemory({ currentUrl, nextUrl, defaultShouldRevalidate }) {
  const current = new URL(currentUrl)
  const next = new URL(nextUrl)
  const tabChanged = current.searchParams.get('tab') !== next.searchParams.get('tab')
  current.searchParams.delete('tab')
  next.searchParams.delete('tab')
  if (tabChanged && current.href === next.href) return false
  return defaultShouldRevalidate
}
