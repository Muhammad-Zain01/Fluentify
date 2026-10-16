import assert from 'node:assert/strict'
import { test } from 'node:test'
import { readFile } from 'node:fs/promises'
import { applyPageMeta, defaultMeta, formatTitle, pageMeta } from '../src/app/pageMeta.js'

// Just enough of document.head for attribute selectors like meta[name="description"].
function fakeDocument() {
  const elements = []
  const element = tag => {
    const item = { tag, attributes: {}, setAttribute: (name, value) => { item.attributes[name] = value }, remove: () => elements.splice(elements.indexOf(item), 1) }
    return item
  }
  const head = {
    querySelector(selector) {
      const [, tag, name, value] = selector.match(/^(\w+)\[(\w+)="([^"]+)"\]$/)
      return elements.find(item => item.tag === tag && item.attributes[name] === value) || null
    },
    append(item) { elements.push(item) },
  }
  const doc = { title: '', head, createElement: element }
  const read = selector => head.querySelector(selector)?.attributes
  return { doc, read }
}

test('every page has a unique title and a search-friendly description', () => {
  const pages = Object.values(pageMeta)
  assert.equal(new Set(pages.map(page => page.title)).size, pages.length)
  for (const { title, description } of [...pages, defaultMeta]) {
    assert.ok((title === defaultMeta.title ? title : formatTitle(title)).length <= 70, title)
    assert.ok(description.length >= 70 && description.length <= 160, `${title}: ${description.length} characters`)
  }
})

test('index.html defaults match the app defaults', async () => {
  const html = await readFile(new URL('../index.html', import.meta.url), 'utf8')
  assert.ok(html.includes(`<title>${defaultMeta.title}</title>`))
  assert.ok(html.includes(`<meta name="description" content="${defaultMeta.description}" />`))
})

test('route metadata updates title, description, social tags, canonical and robots', () => {
  const { doc, read } = fakeDocument()
  applyPageMeta(pageMeta.practice, { doc, url: 'http://localhost:5173/sessions/abc?q=hi' })
  assert.equal(doc.title, 'Practice Session | English Learning')
  assert.equal(read('meta[property="og:title"]').content, doc.title)
  assert.equal(read('meta[name="twitter:title"]').content, doc.title)
  assert.equal(read('meta[name="description"]').content, pageMeta.practice.description)
  assert.equal(read('meta[property="og:description"]').content, pageMeta.practice.description)
  assert.equal(read('link[rel="canonical"]').href, 'http://localhost:5173/sessions/abc')
  assert.equal(read('meta[property="og:url"]').content, 'http://localhost:5173/sessions/abc')
  assert.equal(read('meta[name="robots"]').content, 'noindex')

  applyPageMeta({ title: 'Ordering coffee' }, { doc, titleOnly: true })
  assert.equal(doc.title, 'Ordering coffee | English Learning')
  assert.equal(read('meta[name="description"]').content, pageMeta.practice.description)

  applyPageMeta(pageMeta.vocabulary, { doc, url: 'http://localhost:5173/vocabulary' })
  assert.equal(doc.title, 'Vocabulary | English Learning')
  assert.equal(read('link[rel="canonical"]').href, 'http://localhost:5173/vocabulary')
  assert.equal(read('meta[name="robots"]'), undefined)

  applyPageMeta(undefined, { doc, url: 'http://localhost:5173/' })
  assert.equal(doc.title, defaultMeta.title)
  assert.equal(read('meta[name="description"]').content, defaultMeta.description)
})
