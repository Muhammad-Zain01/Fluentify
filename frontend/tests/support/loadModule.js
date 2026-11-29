// Loads one source file in a VM with chosen fakes. Run with --experimental-vm-modules.
import { readFile } from 'node:fs/promises'
import vm from 'node:vm'

/**
 * `dependencies` maps part of an import path to a fake module. Small shared
 * modules in `src/lib` that aren't faked are loaded for real, with the same fakes.
 */
export async function loadModule(path, dependencies, context) {
  const loaded = new Map()
  const source = async url => new vm.SourceTextModule(await readFile(url, 'utf8'), { context, identifier: url.href })

  function resolve(specifier, referrer) {
    const key = Object.keys(dependencies).sort((a, b) => b.length - a.length).find(name => specifier.includes(name))
    if (key) return dependencies[key]
    if (!specifier.includes('/lib/')) throw new Error(`Unexpected import: ${specifier}`)
    const url = new URL(specifier.endsWith('.js') ? specifier : `${specifier}.js`, referrer.identifier)
    if (!loaded.has(url.href)) loaded.set(url.href, source(url))
    return loaded.get(url.href)
  }

  const module = await source(new URL(path, new URL('../', import.meta.url)))
  await module.link(resolve)
  await module.evaluate()
  return module.namespace
}
