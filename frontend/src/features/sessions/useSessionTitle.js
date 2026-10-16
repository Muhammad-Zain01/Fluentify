import { useEffect, useState } from 'react'
import { applyPageMeta } from '../../app/pageMeta'
import { getSession, regenerateSessionTitle, renameSession } from './api'

// The open conversation's title and summary: loaded once, replaced by the
// server's automatic title, a rename, or a regenerated title. The page remounts
// for each session, so sessionId is fixed for the hook's lifetime.
export function useSessionTitle(sessionId, generated, notify) {
  const [details, setDetails] = useState({ title: null, summary: null })
  const [loading, setLoading] = useState(true)
  const [pending, setPending] = useState(null)
  const [seenGenerated, setSeenGenerated] = useState(generated)

  // Apply a newly generated title while rendering, not in an effect.
  if (generated !== seenGenerated) {
    setSeenGenerated(generated)
    if (generated?.id === sessionId) setDetails({ title: generated.title, summary: generated.summary })
  }

  useEffect(() => {
    const controller = new AbortController()
    getSession(sessionId, { signal: controller.signal })
      .then(session => setDetails({ title: session.title, summary: session.summary }))
      // The chat reports connection problems; the header falls back to a default title.
      .catch(() => {})
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [sessionId])

  // The tab shows the conversation's name once known; the layout resets it on navigation.
  useEffect(() => {
    if (details.title) applyPageMeta({ title: details.title }, { titleOnly: true })
  }, [details.title])

  async function run(kind, operation, success) {
    if (pending) return
    setPending(kind)
    try {
      const session = await operation()
      setDetails({ title: session.title, summary: session.summary })
      notify.success(success)
    } catch (error) {
      notify.error(error.message || 'The title could not be changed.')
    } finally {
      setPending(null)
    }
  }

  function rename(value) {
    const title = value.trim()
    if (!title || title === details.title) return
    void run('rename', () => renameSession(sessionId, title), 'Title saved')
  }

  function regenerate() {
    void run('regenerate', () => regenerateSessionTitle(sessionId), 'New title generated')
  }

  return { ...details, loading, renaming: pending === 'rename', regenerating: pending === 'regenerate', rename, regenerate }
}
