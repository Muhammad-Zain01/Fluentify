import { ignoringSearchParams } from '../../lib/revalidation.js'
import { settle } from '../../lib/settle.js'
import { listMistakeGroups, listPersonalMemories } from './api'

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
export const shouldRevalidateMemory = ignoringSearchParams(['tab'])
