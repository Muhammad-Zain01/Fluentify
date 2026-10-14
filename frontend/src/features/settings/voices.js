// Tutor voices offered in Settings: Kokoro's current female English voices.
// The planned GET /api/settings/voices returns the same shape; this list is the
// fallback until that endpoint exists and is filtered the same way.
export const DEFAULT_VOICE = 'af_heart'

export const PREVIEW_TEXT = "Hi! I'm your English tutor. Let's practice speaking together today."
export const PREVIEW_TEXT_MAX = 200

export const ACCENTS = [
  { key: 'american', prefix: 'af_', label: 'American English' },
  { key: 'british', prefix: 'bf_', label: 'British English' },
]

export const VOICE_CATALOG = [
  'af_heart', 'af_alloy', 'af_aoede', 'af_bella', 'af_jessica', 'af_kore', 'af_nicole', 'af_nova', 'af_river', 'af_sarah', 'af_sky',
  'bf_alice', 'bf_emma', 'bf_isabella', 'bf_lily',
].map(id => ({ id, name: voiceName(id) }))

// Short, subjective notes on how each voice sounds, shown instead of the raw voice key.
export const VOICE_DESCRIPTIONS = {
  af_heart: 'Warm and friendly, the all-round default',
  af_alloy: 'Clear and balanced, easy to follow',
  af_aoede: 'Soft and melodic, gentle pacing',
  af_bella: 'Bright and expressive, lively tone',
  af_jadzia: 'Poised and clear, measured delivery',
  af_jessica: 'Casual and conversational',
  af_kore: 'Calm and steady, relaxed pace',
  af_nicole: 'Smooth and quiet, soothing',
  af_nova: 'Crisp and energetic',
  af_river: 'Even and natural, neutral tone',
  af_sarah: 'Friendly and approachable',
  af_sky: 'Light and airy, upbeat',
  bf_alice: 'Polished British, clear and precise',
  bf_emma: 'Warm British, natural and conversational',
  bf_isabella: 'Refined British, graceful delivery',
  bf_lily: 'Soft and gentle British',
}

/** Female English voices only (af_/bf_), skipping legacy v0 variants such as af_v0bella. */
export function isSelectableVoice(id) {
  return typeof id === 'string' && /^(af|bf)_[a-z]+$/.test(id) && !/^[ab]f_v0/.test(id)
}

/** "af_heart" → "Heart". */
export function voiceName(id) {
  const name = String(id).replace(/^[a-z]{2}_/, '')
  return name.charAt(0).toUpperCase() + name.slice(1)
}

/** Keeps valid voices from an API response, with a readable name for each. */
export function normalizeVoices(voices) {
  if (!Array.isArray(voices)) return []
  const seen = new Set()
  return voices.flatMap(voice => {
    const id = typeof voice === 'string' ? voice : voice?.id
    if (!isSelectableVoice(id) || seen.has(id)) return []
    seen.add(id)
    const name = typeof voice?.name === 'string' && voice.name.trim() ? voice.name.trim() : voiceName(id)
    return [{ id, name }]
  })
}

/** Ant Design Select option groups: American first, then British; empty groups are dropped. */
export function voiceOptionGroups(voices) {
  return ACCENTS.map(accent => ({
    key: accent.key,
    label: accent.label,
    options: voices.filter(voice => voice.id.startsWith(accent.prefix)).map(voice => ({ value: voice.id, label: voice.name })),
  })).filter(group => group.options.length)
}
