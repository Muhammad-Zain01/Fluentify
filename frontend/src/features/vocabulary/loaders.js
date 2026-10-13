import { getVocabularyStats, listVocabulary } from './api'
import { vocabularyFilters } from './presentation'

export async function vocabularyLoader({ request }) {
  const filters = vocabularyFilters(new URL(request.url).searchParams)
  // Stats only feed the summary cards and charts; the list still loads if they fail.
  const [page, stats] = await Promise.all([
    listVocabulary(filters, { signal: request.signal }),
    getVocabularyStats({ signal: request.signal }).catch(() => null),
  ])
  return { page, stats, filters }
}
