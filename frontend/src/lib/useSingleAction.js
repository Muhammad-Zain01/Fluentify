import { useEffect, useRef, useState } from 'react'

/**
 * One server action at a time. Repeated clicks are ignored while it runs, and
 * leaving the page cancels it. `pending` is the `key` of what is running.
 */
export function useSingleAction() {
  const controllerRef = useRef(null)
  const [pending, setPending] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => () => {
    controllerRef.current?.abort()
    controllerRef.current = null
  }, [])

  async function run(key, action, { then, failure }) {
    if (controllerRef.current) return
    const controller = new AbortController()
    controllerRef.current = controller
    setPending(key)
    setError('')
    try {
      const result = await action(controller.signal)
      if (controllerRef.current !== controller) return
      await then(result)
    } catch (actionError) {
      if (controllerRef.current === controller && !controller.signal.aborted) setError(actionError.message || failure)
    } finally {
      if (controllerRef.current === controller) {
        controllerRef.current = null
        setPending(null)
      }
    }
  }

  return { pending, error, run, clearError: () => setError('') }
}
