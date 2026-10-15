import { listMistakeGroups, listPersonalMemories } from '../memory/api'
import { getProgressStatus, listProgressReports } from '../progress/api'

const settle = promise => promise.then(
  data => ({ data, error: null }),
  error => ({ data: null, error: error.message || 'Could not load this section.' }),
)

/** Each source loads on its own: one failing still shows the others with its error. */
export async function personalLoader({ request }) {
  const options = { signal: request.signal }
  const [personal, mistakes, progress, history] = await Promise.all([
    settle(listPersonalMemories(options)),
    settle(listMistakeGroups(options)),
    settle(getProgressStatus(options)),
    settle(listProgressReports(12, options)),
  ])
  return {
    personal: { page: personal.data, error: personal.error },
    mistakes: { page: mistakes.data, error: mistakes.error },
    progress: { status: progress.data, error: progress.error },
    history: { reports: history.data ?? [], error: history.error },
  }
}

/** Switching tabs only changes `?tab=`; it must not reload the page data. */
export function shouldRevalidatePersonal({ currentUrl, nextUrl, defaultShouldRevalidate }) {
  const current = new URL(currentUrl)
  const next = new URL(nextUrl)
  const tabChanged = current.searchParams.get('tab') !== next.searchParams.get('tab')
  current.searchParams.delete('tab')
  next.searchParams.delete('tab')
  if (tabChanged && current.href === next.href) return false
  return defaultShouldRevalidate
}
