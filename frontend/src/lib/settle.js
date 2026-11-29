/** Lets one part of a page fail without losing the others: resolves to `{ data, error }`. */
export const settle = promise => promise.then(
  data => ({ data, error: null }),
  error => ({ data: null, error: error.message || 'Could not load this section.' }),
)
