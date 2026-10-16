import { API_URL, ApiError } from '../../lib/apiClient'

// Recently spoken terms keep their audio while the page is open, so replaying is
// instant. Requests are cached too, so quick repeated clicks share one download.
const cache = new Map()
const CACHE_LIMIT = 30
let playing = null

async function download(text) {
  const response = await fetch(`${API_URL}/api/voice/speak`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }),
  })
  if (!response.ok) throw new ApiError('Pronunciation is unavailable. Check that the speech service is running.', response.status)
  return URL.createObjectURL(await response.blob())
}

function audioFor(text) {
  if (cache.has(text)) return cache.get(text)
  const url = download(text)
  cache.set(text, url)
  // A failed download is not kept, so the next click tries again.
  url.catch(() => { if (cache.get(text) === url) cache.delete(text) })
  if (cache.size > CACHE_LIMIT) {
    const [oldest] = cache.keys()
    const expired = cache.get(oldest)
    cache.delete(oldest)
    void expired.then(value => URL.revokeObjectURL(value), () => {})
  }
  return url
}

/** Speak a vocabulary term with the tutor's voice; resolves when playback ends. */
export async function pronounce(text) {
  const url = await audioFor(text)
  playing?.pause()
  const audio = new Audio(url)
  playing = audio
  await new Promise((resolve, reject) => {
    audio.onended = resolve
    audio.onpause = resolve
    audio.onerror = () => reject(new ApiError('The pronunciation could not be played.', 0))
    audio.play().catch(reject)
  })
}
