import { useNavigate } from 'react-router'
import { paths } from '../../app/paths'
import { useSingleAction } from '../../lib/useSingleAction'
import { startAttempt } from './api'

/** Starts a lesson attempt (its own conversation) and opens it. */
export function useStartLesson() {
  const navigate = useNavigate()
  const { pending, error, run, clearError } = useSingleAction()

  /** `key` names what is starting (a lesson or plan slot) so only its button shows a spinner. */
  function startLesson(lesson, { kind = 'lesson', planItemId = null, key = lesson.id } = {}) {
    return run(key, signal => startAttempt(lesson.id, { kind, planItemId }, { signal }), {
      failure: 'The lesson could not be started.',
      then: attempt => navigate(paths.lesson(lesson.id, attempt.session_id)),
    })
  }

  return { starting: pending, error, startLesson, clearError }
}
