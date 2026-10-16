const ITEM_TYPES = new Set(['word', 'phrasal_verb', 'phrase', 'idiom'])

function text(value) {
  return typeof value === 'string' && value.trim() ? value.trim() : null
}

/**
 * Live vocabulary suggestions from the voice socket (`session.ready.vocabulary` or a
 * `vocabulary.suggestions` event). Malformed items are dropped; null when there are none.
 */
export function parseSuggestions(value) {
  if (!value || typeof value !== 'object' || !Array.isArray(value.items)) return null
  const items = value.items.flatMap(item => {
    const id = text(item?.id)
    const term = text(item?.term)
    const definition = text(item?.definition)
    if (!id || !term || !definition || !ITEM_TYPES.has(item.item_type)) return []
    return [{ id, term, definition, item_type: item.item_type, part_of_speech: text(item.part_of_speech),
      example: text(item.example), used: item.used === true }]
  })
  return items.length ? { scenario: text(value.scenario), items } : null
}
