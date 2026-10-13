import { ApiError, request } from '../../lib/apiClient'
import { vocabularyQuery } from './presentation'

async function requestVocabulary(path, options) {
  try {
    return await request(`/api/vocabulary${path}`, options)
  } catch (error) {
    // A 404 for an item means it no longer exists; for the collection it means an outdated backend.
    if (error instanceof ApiError && error.status === 404 && !/^\/[\w-]{36}$/.test(path)) {
      throw new ApiError('The vocabulary API is unavailable. Restart the backend to load the latest routes.', 404)
    }
    throw error
  }
}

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
