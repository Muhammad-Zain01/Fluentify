import { listMistakeGroups, listPersonalMemories } from './api'

const settle = promise => promise.then(
  data => ({ data, error: null }),
  error => ({ data: null, error: error.message || 'Could not load this section.' }),
)

/** Both lists load on their own: one failing still shows the other with its error. */
export async function memoryLoader({ request }) {
  const options = { signal: request.signal }
  const [personal, mistakes] = await Promise.all([
    settle(listPersonalMemories(options)),
    settle(listMistakeGroups(options)),
  ])
  return {
    personal: { page: personal.data, error: personal.error },
    mistakes: { page: mistakes.data, error: mistakes.error },
  }
}

/** Switching tabs only changes `?tab=`; it must not reload the page data. */
export function shouldRevalidateMemory({ currentUrl, nextUrl, defaultShouldRevalidate }) {
  const current = new URL(currentUrl)
  const next = new URL(nextUrl)
  const tabChanged = current.searchParams.get('tab') !== next.searchParams.get('tab')
  current.searchParams.delete('tab')
  next.searchParams.delete('tab')
  if (tabChanged && current.href === next.href) return false
  return defaultShouldRevalidate
}
