import { featureRequest } from '../../lib/apiClient'

// Both lists are short for one learner; one page of the backend maximum shows them all.
const MEMORY_PAGE_SIZE = 100

const requestMemory = featureRequest('/api/memories', 'memory', path => /\/[\w-]{36}$/.test(path))

export function listPersonalMemories(options = {}) {
  return requestMemory(`/personal?page_size=${MEMORY_PAGE_SIZE}`, options)
}

export function updatePersonalMemory(id, changes) {
  return requestMemory(`/personal/${encodeURIComponent(id)}`, { method: 'PATCH', body: JSON.stringify(changes) })
}

export function deletePersonalMemory(id) {
  return requestMemory(`/personal/${encodeURIComponent(id)}`, { method: 'DELETE' })
}

export function listMistakeGroups(options = {}) {
  return requestMemory(`/mistakes?page_size=${MEMORY_PAGE_SIZE}`, options)
}

export function deleteMistakeGroup(id) {
  return requestMemory(`/mistakes/${encodeURIComponent(id)}`, { method: 'DELETE' })
}
