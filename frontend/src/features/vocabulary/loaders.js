import { listVocabulary } from './api'
import { vocabularyFilters } from './presentation'

export async function vocabularyLoader({ request }) {
  const filters = vocabularyFilters(new URL(request.url).searchParams)
  const page = await listVocabulary(filters, { signal: request.signal })
  return { ...page, filters }
}
