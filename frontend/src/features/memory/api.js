import { ApiError, request } from '../../lib/apiClient'

// Both lists are short for one learner; one page of the backend maximum shows them all.
export const MEMORY_PAGE_SIZE = 100

async function requestMemory(path, options) {
  try {
    return await request(`/api/memories${path}`, options)
  } catch (error) {
    // A 404 for a row means it is gone; for a list it means an outdated backend.
    if (error instanceof ApiError && error.status === 404 && !/\/[\w-]{36}$/.test(path)) {
      throw new ApiError('The memory API is unavailable. Restart the backend to load the latest routes.', 404)
    }
    throw error
  }
}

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
