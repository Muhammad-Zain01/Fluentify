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

export const PAGE_SIZE = 25

const STATUS_FILTERS = ['all', 'active', 'default']

// Columns the table can sort by; values match the API's sort_by.
export const SORT_FIELDS = ['created_at', 'term', 'cefr_level']

const DEFAULT_ORDER = { created_at: 'desc', updated_at: 'desc', term: 'asc', cefr_level: 'desc' }

// Tag colors are Ant Design presets so they follow the theme.
const TYPE_COLORS = {
  noun: 'magenta', verb: 'green', adjective: 'blue', adverb: 'cyan',
  phrasal_verb: 'orange', phrase: 'purple', idiom: 'gold',
}

export function typeLabel(value) {
  return ITEM_TYPES.find(type => type.value === value)?.label || value
}

export function categoryLabel(value) {
  return CATEGORIES.find(category => category.value === value)?.label || value
}

/** The tag shown in the Type column: part of speech for words, otherwise the item type. */
export function typeTag(item) {
  const key = item.item_type === 'word' && item.part_of_speech ? item.part_of_speech : item.item_type
  const label = key === item.item_type ? typeLabel(key) : key.charAt(0).toUpperCase() + key.slice(1)
  return { label, color: TYPE_COLORS[key] || 'default' }
}

// Only known filter values reach the API; anything else falls back to the default list.
export function vocabularyFilters(searchParams) {
  const status = searchParams.get('status')
  const type = searchParams.get('type')
  const category = searchParams.get('category')
  const level = searchParams.get('level')
  const sort = SORT_FIELDS.includes(searchParams.get('sort')) ? searchParams.get('sort') : 'created_at'
  const order = searchParams.get('order')
  const page = Number.parseInt(searchParams.get('page'), 10)
  return {
    status: STATUS_FILTERS.includes(status) ? status : 'all',
    type: ITEM_TYPES.some(item => item.value === type) ? type : null,
    category: CATEGORIES.some(item => item.value === category) ? category : null,
    level: CEFR_LEVELS.includes(level) ? level : null,
    sort,
    order: order === 'asc' || order === 'desc' ? order : DEFAULT_ORDER[sort],
    search: (searchParams.get('q') || '').trim().slice(0, 120),
    page: Number.isInteger(page) && page > 1 ? page : 1,
  }
}

export function vocabularyQuery({ status = 'all', type = null, category = null, level = null, sort = 'created_at', order, search = '', page = 1, pageSize = PAGE_SIZE } = {}) {
  const params = new URLSearchParams({ status, page: String(page), page_size: String(pageSize), sort_by: sort, order: order || DEFAULT_ORDER[sort] })
  if (type) params.set('item_type', type)
  if (category) params.set('category', category)
  if (level) params.set('cefr_level', level)
  if (search) params.set('search', search)
  return params.toString()
}

/**
 * Split an example sentence so the vocabulary item can be highlighted.
 * Each word may take an ending (look → looking, mitigate → mitigates); short
 * words must match exactly so "to" does not highlight "today".
 */
export function highlightParts(text, term) {
  const words = (term || '').replace(/\.{3}|…/g, ' ').trim().split(/\s+/).filter(Boolean)
  if (!text || !words.length) return [{ text: text || '', match: false }]
  const pattern = words.map(word => {
    const escaped = word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    return word.length >= 3 ? `${escaped.replace(/e$/i, '')}\\w*` : escaped
  }).join('\\s+')
  const regex = new RegExp(`\\b(${pattern})\\b`, 'i')
  const found = regex.exec(text)
  if (!found) return [{ text, match: false }]
  return [
    { text: text.slice(0, found.index), match: false },
    { text: found[0], match: true },
    { text: text.slice(found.index + found[0].length), match: false },
  ].filter(part => part.text)
}

/** Largest categories for the donut; the rest are grouped as Others. Values are whole percentages. */
export function categoryDistribution(byCategory, limit = 4) {
  const total = byCategory.reduce((sum, row) => sum + row.count, 0)
  if (!total) return []
  const named = byCategory.filter(row => row.category)
  const top = named.slice(0, limit).map(row => ({ name: categoryLabel(row.category), count: row.count }))
  const rest = total - top.reduce((sum, row) => sum + row.count, 0)
  const rows = rest > 0 ? [...top, { name: 'Others', count: rest }] : top
  return rows.map(row => ({ ...row, value: Math.round((row.count / total) * 100) }))
}
