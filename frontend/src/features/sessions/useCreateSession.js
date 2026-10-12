import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { paths } from '../../app/paths'
import { createSession } from './api'

export function useCreateSession() {
  const navigate = useNavigate()
  const pendingRef = useRef(null)
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => () => {
    pendingRef.current?.abort()
    pendingRef.current = null
  }, [])

  async function startNewSession(onCreated) {
    if (pendingRef.current) return
    const controller = new AbortController()
    pendingRef.current = controller
    setCreating(true)
    setError('')
    try {
      const session = await createSession(null, { signal: controller.signal })
      if (pendingRef.current !== controller) return
      onCreated?.()
      await navigate(paths.practice(session.id))
    } catch (requestError) {
      if (pendingRef.current === controller && !controller.signal.aborted) {
        setError(requestError.message || 'The session could not be created.')
      }
    } finally {
      if (pendingRef.current === controller) {
        pendingRef.current = null
        setCreating(false)
      }
    }
  }

  return { creating, error, startNewSession }
}
