import { getProgressStatus, listProgressReports } from '../progress/api'

const settle = promise => promise.then(
  data => ({ data, error: null }),
  error => ({ data: null, error: error.message || 'Could not load this section.' }),
)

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
