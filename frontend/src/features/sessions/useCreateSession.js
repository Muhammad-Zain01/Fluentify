import { useNavigate } from 'react-router'
import { paths } from '../../app/paths'
import { useSingleAction } from '../../lib/useSingleAction'
import { createSession } from './api'

export function useCreateSession() {
  const navigate = useNavigate()
  const { pending, error, run } = useSingleAction()

  function startNewSession(onCreated) {
    return run(true, signal => createSession(null, { signal }), {
      failure: 'The session could not be created.',
      then: async session => {
        onCreated?.()
        await navigate(paths.practice(session.id))
      },
    })
  }

  return { creating: pending !== null, error, startNewSession }
}
