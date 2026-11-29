import { useEffect, useState } from 'react'
import { listProviderModels } from './aiApi'

const NONE = []

/** The models a provider offers. `version` reloads the list, for example after a key changes. */
export function useProviderModels(provider, kind, version = '') {
  const request = `${provider}:${kind}:${version}`
  const [result, setResult] = useState({ request: null, models: NONE, error: null })

  useEffect(() => {
    if (provider === 'local') return undefined
    const controller = new AbortController()
    listProviderModels(provider, kind, { signal: controller.signal }).then(
      models => setResult({ request, models, error: null }),
      error => { if (!controller.signal.aborted) setResult({ request, models: NONE, error: error.message }) },
    )
    return () => controller.abort()
  }, [provider, kind, request])

  const current = result.request === request
  return {
    models: current ? result.models : NONE,
    error: current ? result.error : null,
    loading: provider !== 'local' && !current,
  }
}
