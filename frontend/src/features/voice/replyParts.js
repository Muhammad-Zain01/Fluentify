// Ordered reply parts: text and visual teaching cards, as sent by the backend.
// The backend is the schema authority; this mirrors its limits so a bad or
// unknown payload is ignored instead of rendered.

const LIMITS = { sentence: 500, short: 100, field: 300, key: 60 }

export const CARD_FIELDS = {
  alternative: { original: 'sentence', alternative: 'sentence', explanation: 'field' },
  vocabulary: { expression: 'short', meaning: 'field', example: 'field' },
  grammar: { rule: 'field', pattern: 'field', example: 'field' },
  pronunciation: { word: 'short', pronunciation: 'short', tip: 'field' },
  practice: { instruction: 'field', hint: 'field' },
}
// A correction card lists up to MAX_CORRECTIONS fixes, each with these fields.
// `pattern` names the backend's recurring mistake group; it is stored, not shown.
const CORRECTION_ITEM = { original: 'sentence', corrected: 'sentence', reason: 'field', pattern: 'key' }
export const MAX_CORRECTIONS = 4
// Short descriptions are optional: the tutor adds one only when it helps.
const OPTIONAL = new Set(['explanation', 'example', 'tip', 'hint'])
const CORRECTION_OPTIONAL = new Set(['reason', 'pattern'])
const MAX_CARDS = 2

const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value)

/** Trimmed text fields, or null when a field is unknown, missing, empty or too long. */
function validateFields(value, fields, optional = OPTIONAL) {
  if (!isObject(value)) return null
  for (const key of Object.keys(value)) if (!Object.hasOwn(fields, key)) return null
  const data = {}
  for (const [key, limit] of Object.entries(fields)) {
    if (!Object.hasOwn(value, key)) {
      if (optional.has(key)) continue
      return null
    }
    const text = value[key]
    if (typeof text !== 'string' || !text.trim() || text.trim().length > LIMITS[limit]) return null
    data[key] = text.trim()
  }
  return data
}

function validateCorrection(data) {
  if (!isObject(data) || Object.keys(data).length !== 1 || !Array.isArray(data.items)) return null
  if (!data.items.length || data.items.length > MAX_CORRECTIONS) return null
  const items = data.items.map(item => validateFields(item, CORRECTION_ITEM, CORRECTION_OPTIONAL))
  return items.every(Boolean) ? { items } : null
}

// A clue quotes the learner's sentence and gives a hint for its level (1–4); only level 4 has the answer.
const CLUE_FIELDS = { sentence: 'sentence', hint: 'field', answer: 'sentence', pattern: 'key' }
export const MAX_CLUE_LEVEL = 4

function validateClue(data) {
  if (!isObject(data)) return null
  const { level, choices, ...rest } = data
  if (!Number.isInteger(level) || level < 1 || level > MAX_CLUE_LEVEL) return null
  const fields = validateFields(rest, CLUE_FIELDS, new Set(['hint', 'answer', 'pattern']))
  if (!fields || (fields.answer && level !== MAX_CLUE_LEVEL)) return null
  if (choices !== undefined) {
    if (!Array.isArray(choices) || choices.length < 2 || choices.length > 3) return null
    if (!choices.every(choice => typeof choice === 'string' && choice.trim() && choice.trim().length <= LIMITS.short)) return null
    return { ...fields, level, choices: choices.map(choice => choice.trim()) }
  }
  return { ...fields, level }
}

/** A normalized `{type, data}` card, or null when the payload must be ignored. */
export function validateCard(value) {
  if (!isObject(value) || Object.keys(value).length !== 2 || !isObject(value.data)) return null
  if (value.type === 'clue') {
    const data = validateClue(value.data)
    return data && { type: value.type, data }
  }
  if (value.type === 'correction') {
    const data = validateCorrection(value.data)
    return data && { type: value.type, data }
  }
  const fields = Object.hasOwn(CARD_FIELDS, value.type) ? CARD_FIELDS[value.type] : null
  const data = fields && validateFields(value.data, fields)
  return data && { type: value.type, data }
}

/** Validate a stored or final parts array; null means show the plain text instead. */
export function validateParts(value) {
  if (!Array.isArray(value) || !value.length) return null
  const parts = []
  for (const part of value) {
    if (isObject(part) && part.type === 'text' && isObject(part.data) && typeof part.data.text === 'string') {
      parts.push({ type: 'text', data: { text: part.data.text } })
      continue
    }
    const card = validateCard(part)
    if (!card) return null
    parts.push(card)
  }
  return parts.filter(part => part.type !== 'text').length <= MAX_CARDS ? parts : null
}

export const hasCards = parts => Array.isArray(parts) && parts.some(part => part.type !== 'text')

/** Append streamed text at the backend-assigned index (or to the current text part). */
export function addTextPart(parts, index, text) {
  const next = [...parts]
  const at = Number.isInteger(index) ? index : Math.max(0, next.length - (next.at(-1)?.type === 'text' ? 1 : 0))
  const current = next[at]
  if (current && current.type !== 'text') return parts
  next[at] = { type: 'text', data: { text: (current?.data.text ?? '') + text } }
  return next
}

/** Place a card at its index once; duplicates and conflicting indexes are ignored. */
export function addCardPart(parts, index, value) {
  const card = validateCard(value)
  if (!card || !Number.isInteger(index) || index < 0 || parts[index]) return parts
  if (parts.filter(part => part.type !== 'text').length >= MAX_CARDS) return parts
  const next = [...parts]
  next[index] = card
  return next
}

/** Parts to render: holes from out-of-order events are skipped, empty text is dropped. */
export function visibleParts(parts) {
  return (parts ?? []).filter(part => part && (part.type !== 'text' || part.data.text.trim()))
}

/**
 * Word-level changes between the learner's wording and the correction,
 * for highlighting. Returns [{ text, changed }] for each side.
 */
export function diffWords(original, corrected) {
  const a = original.split(/(\s+)/).filter(Boolean)
  const b = corrected.split(/(\s+)/).filter(Boolean)
  // Long sentences are bounded by the schema (500 chars), so an LCS table is cheap.
  const table = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0))
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      table[i][j] = a[i] === b[j] ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1])
    }
  }
  const before = []
  const after = []
  let i = 0
  let j = 0
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && a[i] === b[j]) {
      before.push({ text: a[i++], changed: false })
      after.push({ text: b[j++], changed: false })
    } else if (j < b.length && (i >= a.length || table[i][j + 1] >= table[i + 1][j])) {
      after.push({ text: b[j++], changed: !/^\s+$/.test(b[j - 1]) })
    } else {
      before.push({ text: a[i++], changed: !/^\s+$/.test(a[i - 1]) })
    }
  }
  return { before: merge(before), after: merge(after) }
}

function merge(tokens) {
  // A space between two changed words belongs to the change, so a changed phrase reads as one highlight.
  tokens.forEach((token, index) => {
    if (!token.changed && /^\s+$/.test(token.text) && tokens[index - 1]?.changed && tokens[index + 1]?.changed) token.changed = true
  })
  const out = []
  for (const token of tokens) {
    const last = out.at(-1)
    if (last && last.changed === token.changed) last.text += token.text
    else out.push({ ...token })
  }
  return out
}
