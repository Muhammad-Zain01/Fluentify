import { settle } from '../../lib/settle.js'
import { getProgressStatus, listProgressReports } from '../progress/api'

/** Each source loads on its own: one failing still shows the other with its error. */
export async function personalLoader({ request }) {
  const options = { signal: request.signal }
  const [progress, history] = await Promise.all([
    settle(getProgressStatus(options)),
    settle(listProgressReports(12, options)),
  ])
  return {
    progress: { status: progress.data, error: progress.error },
    history: { reports: history.data ?? [], error: history.error },
  }
}
