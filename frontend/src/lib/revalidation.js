/**
 * A route's `shouldRevalidate` for filters and tabs kept in the address: changing
 * only these search params must not reload the page's data.
 */
export function ignoringSearchParams(keys) {
  return ({ currentUrl, nextUrl, defaultShouldRevalidate }) => {
    const current = new URL(currentUrl)
    const next = new URL(nextUrl)
    const changed = keys.some(key => current.searchParams.get(key) !== next.searchParams.get(key))
    for (const key of keys) {
      current.searchParams.delete(key)
      next.searchParams.delete(key)
    }
    return changed && current.href === next.href ? false : defaultShouldRevalidate
  }
}
