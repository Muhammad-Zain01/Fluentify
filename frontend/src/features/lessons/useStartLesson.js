import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { paths } from '../../app/paths'
import { startAttempt } from './api'

/** Starts a lesson attempt (its own conversation) and opens it. */
export function useStartLesson() {
  const navigate = useNavigate()
  const pendingRef = useRef(null)
  const [starting, setStarting] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => () => {
    pendingRef.current?.abort()
    pendingRef.current = null
  }, [])

  /** `key` names what is starting (a lesson or plan slot) so only its button shows a spinner. */
  async function startLesson(lesson, { kind = 'lesson', planItemId = null, key = lesson.id } = {}) {
    if (pendingRef.current) return
    const controller = new AbortController()
    pendingRef.current = controller
    setStarting(key)
    setError('')
    try {
      const attempt = await startAttempt(lesson.id, { kind, planItemId }, { signal: controller.signal })
      if (pendingRef.current !== controller) return
      await navigate(paths.lesson(lesson.id, attempt.session_id))
    } catch (requestError) {
      if (pendingRef.current === controller && !controller.signal.aborted) {
        setError(requestError.message || 'The lesson could not be started.')
      }
    } finally {
      if (pendingRef.current === controller) {
        pendingRef.current = null
        setStarting(null)
      }
    }
  }

  return { starting, error, startLesson, clearError: () => setError('') }
}
