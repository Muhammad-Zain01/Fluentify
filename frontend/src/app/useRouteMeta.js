import { useEffect } from 'react'
import { useLocation, useMatches } from 'react-router'
import { applyPageMeta } from './pageMeta'

// Applies the deepest matched route's `handle.meta` after each navigation.
// Pages that learn a better title later (a session's name) call
// applyPageMeta(..., { titleOnly: true }) once it is known.
export function useRouteMeta() {
  const matches = useMatches()
  const { pathname } = useLocation()
  const meta = matches.findLast(match => match.handle?.meta)?.handle.meta
  useEffect(() => { applyPageMeta(meta) }, [meta, pathname])
}
