export const siteName = 'Fluentify'

// Shown before the app loads and for routes without their own metadata.
// Keep in sync with the defaults in index.html.
export const defaultMeta = {
  title: 'Fluentify — Practice English Through Voice Conversations',
  description: 'Build confident English speaking skills through natural voice conversations with Mira, your AI tutor, plus vocabulary practice and progress reports.',
}

// Per-route titles and descriptions, attached to routes as `handle.meta`.
// Personal conversations are not useful search results, so they are noindex.
export const pageMeta = {
  dashboard: {
    title: 'Dashboard',
    description: 'See your English speaking and vocabulary progress at a glance, review recent practice sessions with Mira, and pick what to practise next.',
  },
  sessions: {
    title: 'Practice Sessions',
    description: 'Browse and search your English voice conversations with Mira, pick up a past session where you left off, or start a new speaking practice.',
  },
  practice: {
    title: 'Practice Session',
    description: 'Practise speaking English out loud with Mira, a friendly voice tutor who replies naturally, corrects mistakes, and introduces useful vocabulary.',
    robots: 'noindex',
  },
  lessons: {
    title: 'Lessons',
    description: 'Goal-based English lessons that fix one mistake at a time, plus personal lessons Mira builds from the mistakes she remembers from your sessions.',
  },
  lesson: {
    title: 'Lesson',
    description: 'Work through a goal-based English lesson with Mira: one task at a time, live progress toward each goal, and a clock against the usual lesson time.',
    robots: 'noindex',
  },
  vocabulary: {
    title: 'Vocabulary',
    description: 'Review the English words, phrasal verbs, phrases and idioms you have met in conversation, and track which ones you are actively using.',
  },
  personal: {
    title: 'Progress Reports',
    description: 'Read weekly reports on your English speaking: your overall level, skill scores since the last report, and clear suggestions for what to work on next.',
  },
  memory: {
    title: 'Memory & Mistakes',
    description: 'See what Mira remembers about you, your goals and plans, and the English mistakes you make most often, so every session feels personal.',
  },
  settings: {
    title: 'Settings',
    description: 'Set your learning preferences, connect OpenRouter, OpenAI or Anthropic, and choose the AI model and voice for your English practice with Mira.',
  },
  notFound: {
    title: 'Page Not Found',
    description: 'This page or practice session could not be found. Return to your sessions to keep practising English with Mira.',
    robots: 'noindex',
  },
}

export function formatTitle(title) {
  return title ? `${title} | ${siteName}` : defaultMeta.title
}

function setTag(doc, selector, create, value) {
  let element = doc.head.querySelector(selector)
  if (value == null) return element?.remove()
  if (!element) {
    element = doc.createElement(create.tag)
    for (const [name, attribute] of Object.entries(create.attributes)) element.setAttribute(name, attribute)
    doc.head.append(element)
  }
  element.setAttribute(create.tag === 'link' ? 'href' : 'content', value)
}

const named = name => [`meta[name="${name}"]`, { tag: 'meta', attributes: { name } }]
const property = name => [`meta[property="${name}"]`, { tag: 'meta', attributes: { property: name } }]

// Updates the tab title, description, social tags and canonical URL. The
// canonical drops query strings so filtered lists share one URL. Passing only
// a title (e.g. a session's name) keeps the current route's description.
export function applyPageMeta(meta = {}, { doc = document, url, titleOnly = false } = {}) {
  const title = formatTitle(meta.title)
  doc.title = title
  for (const tag of [property('og:title'), named('twitter:title')]) setTag(doc, ...tag, title)
  if (titleOnly) return
  const description = meta.description || defaultMeta.description
  for (const tag of [named('description'), property('og:description'), named('twitter:description')]) setTag(doc, ...tag, description)
  const { origin, pathname } = new URL(url ?? doc.location.href)
  for (const tag of [property('og:url'), ['link[rel="canonical"]', { tag: 'link', attributes: { rel: 'canonical' } }]]) setTag(doc, ...tag, origin + pathname)
  setTag(doc, ...named('robots'), meta.robots ?? null)
}
