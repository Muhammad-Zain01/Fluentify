export const ITEM_TYPES = [
  { value: 'word', label: 'Word' },
  { value: 'phrasal_verb', label: 'Phrasal verb' },
  { value: 'phrase', label: 'Phrase' },
  { value: 'idiom', label: 'Idiom' },
]

export const PARTS_OF_SPEECH = ['noun', 'verb', 'adjective', 'adverb', 'preposition', 'conjunction', 'pronoun', 'interjection']

export const STATUS_FILTERS = ['all', 'active', 'default']

export function typeLabel(value) {
  return ITEM_TYPES.find(type => type.value === value)?.label || value
}

// Only known filter values reach the API; anything else falls back to the default list.
export function vocabularyFilters(searchParams) {
  const status = searchParams.get('status')
  const type = searchParams.get('type')
  return {
    status: STATUS_FILTERS.includes(status) ? status : 'all',
    type: ITEM_TYPES.some(item => item.value === type) ? type : null,
    search: (searchParams.get('q') || '').trim().slice(0, 120),
  }
}

export function vocabularyQuery({ status = 'all', type = null, search = '', limit = 200 } = {}) {
  const params = new URLSearchParams({ status, limit: String(limit) })
  if (type) params.set('item_type', type)
  if (search) params.set('search', search)
  return params.toString()
}
