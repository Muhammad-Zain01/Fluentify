export const ITEM_TYPES = [
  { value: 'word', label: 'Word' },
  { value: 'phrasal_verb', label: 'Phrasal verb' },
  { value: 'phrase', label: 'Phrase' },
  { value: 'idiom', label: 'Idiom' },
]

export const PARTS_OF_SPEECH = ['noun', 'verb', 'adjective', 'adverb', 'preposition', 'conjunction', 'pronoun', 'interjection']

// Slugs match app/domain/vocabulary.py CATEGORIES in the backend.
export const CATEGORIES = [
  { value: 'daily_life', label: 'Daily life' },
  { value: 'people', label: 'People' },
  { value: 'feelings', label: 'Feelings' },
  { value: 'opinions', label: 'Opinions & discussion' },
  { value: 'connectors', label: 'Connectors' },
  { value: 'alternatives', label: 'Better word choices' },
  { value: 'collocations', label: 'Collocations' },
  { value: 'ideas', label: 'Ideas & thinking' },
  { value: 'descriptive', label: 'Descriptive words' },
  { value: 'phrasal_verbs', label: 'Phrasal verbs' },
  { value: 'work', label: 'Work & career' },
  { value: 'money', label: 'Money' },
  { value: 'health', label: 'Health' },
  { value: 'technology', label: 'Technology & media' },
  { value: 'society', label: 'Society & environment' },
  { value: 'travel', label: 'Travel' },
  { value: 'education', label: 'Education' },
  { value: 'reading', label: 'Reading & stories' },
]

export const CEFR_LEVELS = ['A1', 'A2', 'B1', 'B2', 'C1', 'C2']

export const MAX_SYNONYMS = 3

export const PAGE_SIZE = 50

const STATUS_FILTERS = ['all', 'active', 'default']

const SORTS = ['newest', 'term']

export function typeLabel(value) {
  return ITEM_TYPES.find(type => type.value === value)?.label || value
}

export function categoryLabel(value) {
  return CATEGORIES.find(category => category.value === value)?.label || value
}

// Only known filter values reach the API; anything else falls back to the default list.
export function vocabularyFilters(searchParams) {
  const status = searchParams.get('status')
  const type = searchParams.get('type')
  const category = searchParams.get('category')
  const level = searchParams.get('level')
  const sort = searchParams.get('sort')
  const page = Number.parseInt(searchParams.get('page'), 10)
  return {
    status: STATUS_FILTERS.includes(status) ? status : 'all',
    type: ITEM_TYPES.some(item => item.value === type) ? type : null,
    category: CATEGORIES.some(item => item.value === category) ? category : null,
    level: CEFR_LEVELS.includes(level) ? level : null,
    sort: SORTS.includes(sort) ? sort : 'newest',
    search: (searchParams.get('q') || '').trim().slice(0, 120),
    page: Number.isInteger(page) && page > 1 ? page : 1,
  }
}

export function vocabularyQuery({ status = 'all', type = null, category = null, level = null, sort = 'newest', search = '', page = 1, limit = PAGE_SIZE } = {}) {
  const params = new URLSearchParams({ status, limit: String(limit) })
  if (type) params.set('item_type', type)
  if (category) params.set('category', category)
  if (level) params.set('cefr_level', level)
  if (sort !== 'newest') params.set('sort', sort)
  if (search) params.set('search', search)
  if (page > 1) params.set('offset', String((page - 1) * limit))
  return params.toString()
}
