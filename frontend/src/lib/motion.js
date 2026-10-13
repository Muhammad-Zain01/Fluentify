import { useEffect, useState } from 'react'

const query = '(prefers-reduced-motion: reduce)'

export function useReducedMotion() {
  const [reduced, setReduced] = useState(() => typeof window !== 'undefined' && window.matchMedia?.(query).matches)
  useEffect(() => {
    const media = window.matchMedia?.(query)
    if (!media) return undefined
    const update = () => setReduced(media.matches)
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [])
  return reduced
}

// Eases a number from 0 to its value once on mount; instant when motion is reduced.
export function useCountUp(value, duration = 900) {
  const reduced = useReducedMotion()
  const [current, setCurrent] = useState(0)
  useEffect(() => {
    if (reduced) return undefined
    let frame
    const start = performance.now()
    const step = now => {
      const progress = Math.min(1, (now - start) / duration)
      setCurrent(Math.round(value * (1 - (1 - progress) ** 3)))
      if (progress < 1) frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [value, duration, reduced])
  return reduced ? value : current
}
