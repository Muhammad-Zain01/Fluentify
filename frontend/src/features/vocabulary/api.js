import { featureRequest } from '../../lib/apiClient'
import { vocabularyQuery } from './presentation'

const requestVocabulary = featureRequest('/api/vocabulary', 'vocabulary', path => /^\/[\w-]{36}$/.test(path))

export function listVocabulary(filters, options = {}) {
  return requestVocabulary(`?${vocabularyQuery(filters)}`, options)
}

export function getVocabularyStats(options = {}) {
  return requestVocabulary('/stats', options)
}

export function bulkVocabulary(action, ids) {
  return requestVocabulary('/bulk', { method: 'POST', body: JSON.stringify({ action, ids }) })
}

export function createVocabulary(fields) {
  return requestVocabulary('', { method: 'POST', body: JSON.stringify(fields) })
}

export function updateVocabulary(id, changes) {
  return requestVocabulary(`/${encodeURIComponent(id)}`, { method: 'PATCH', body: JSON.stringify(changes) })
}

export function defineVocabulary(term, options = {}) {
  return requestVocabulary('/define', { ...options, method: 'POST', body: JSON.stringify({ term }) })
}

export function archiveVocabulary(id) {
  return requestVocabulary(`/${encodeURIComponent(id)}`, { method: 'DELETE' })
}
