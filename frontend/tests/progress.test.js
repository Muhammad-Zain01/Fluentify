import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
import vm from 'node:vm'
import {
  CEFR_SCALE, cefrCode, changeLabel, historyPoints, insufficientReason, levelChange, levelPosition, levelRange, levelRemaining, progressBand, reportComparison, reportCoverage, skillInsights, reportPeriod, timeAgo, zoomedLevelAxis,
} from '../src/features/progress/presentation.js'

const level = (code, value) => ({ code, value, name: CEFR_SCALE.find(step => step.code === code).name, progress: 0 })
const report = (completed, levelValue) => ({ completed_at: completed, level: levelValue })

test('report coverage describes the period, sessions and age', () => {
  const now = new Date('2026-10-15T12:00:00Z')
  const shown = { period_start: '2026-10-08T12:00:00Z', period_end: '2026-10-15T12:00:00Z', session_count: 1, completed_at: '2026-10-15T09:00:00Z' }
  assert.match(reportPeriod(shown), /Oct 8 – Oct 15/)
  assert.match(reportCoverage(shown, now), /· 1 session · updated 3 h ago$/)
  assert.equal(reportCoverage(null), '')
  assert.equal(timeAgo('2026-10-15T11:59:50Z', now), 'just now')
  assert.equal(timeAgo('2026-10-15T11:40:00Z', now), '20 min ago')
  assert.equal(timeAgo('2026-10-13T12:00:00Z', now), '2 days ago')
  assert.equal(timeAgo('nope', now), '')
})

test('insufficient reports say what is still needed', () => {
  assert.match(insufficientReason({ learner_messages: 12, learner_words: 290 }), /about 8 more messages and 10 more words needed/)
  assert.match(insufficientReason({ learner_messages: 1, learner_words: 400 }), /about 19 more messages needed/)
})

test('history becomes chart points', () => {
  const reports = [
    report('2026-10-15T00:00:00Z', level('C1', 5.05)),
    report('2026-10-11T00:00:00Z', level('B2', 4.9)),
    report('2026-10-07T00:00:00Z', null),
    report('2026-10-04T00:00:00Z', level('B2', 4.4)),
    report('2026-09-28T00:00:00Z', level('B1', 3.8)),
  ]
  assert.deepEqual(historyPoints(reports).map(point => [point.level, point.value]), [['B1', 3.8], ['B2', 4.4], ['B2', 4.9], ['C1', 5.05]])
  assert.deepEqual(historyPoints([]), [])
  const sameDay = historyPoints([report('2026-10-16T15:00:00Z', level('B1', 3.25)), report('2026-10-16T09:00:00Z', level('B1', 3.22))])
  assert.notEqual(sameDay[0].label, sameDay[1].label, 'reports on the same day get a time')
})

test('levels read as a position within a level, and changes as points', () => {
  assert.equal(levelPosition(3.25), 'B1 · 25%')
  assert.equal(levelPosition(3.25, { compact: true }), 'B1 25%')
  assert.equal(levelPosition(3, { compact: true }), 'B1')
  assert.equal(levelPosition(3.999), 'B1 · 99%')
  assert.equal(levelPosition(null), 'No evidence')
  assert.equal(levelChange(3.72, 3.52), -20)
  assert.equal(levelChange(null, 3.5), null)
})

test('the level axis zooms in around the values', () => {
  assert.deepEqual(zoomedLevelAxis([3.22, 3.25]), { domain: [3.1, 3.4], ticks: [3.1, 3.2, 3.3, 3.4] })
  assert.deepEqual(zoomedLevelAxis([2.6, 4.1]).domain, [2.5, 4.5])
  assert.deepEqual(zoomedLevelAxis([]).domain, [1, 7])
})

test('skill changes read as signed labels', () => {
  assert.equal(changeLabel(3), '+3')
  assert.equal(changeLabel(-2), '−2')
  assert.equal(changeLabel(0), '±0')
  assert.equal(changeLabel(null), '')
})

async function loadModule(path, dependencies, context) {
  const module = new vm.SourceTextModule(await readFile(new URL(path, import.meta.url), 'utf8'), { context })
  await module.link(specifier => {
    const key = Object.keys(dependencies).find(name => specifier.includes(name))
    if (!key) throw new Error(`Unexpected import: ${specifier}`)
    return dependencies[key]
  })
  await module.evaluate()
  return module.namespace
}

test('the Personal loader keeps each section when another fails and forwards cancellation', async () => {
  const context = vm.createContext({ URL })
  const signals = []
  const progress = new vm.SyntheticModule(['getProgressStatus', 'listProgressReports'], function () {
    this.setExport('getProgressStatus', async options => { signals.push(options.signal); throw new Error('Progress is unavailable.') })
    this.setExport('listProgressReports', async (limit, options) => { signals.push(options.signal); return [{ id: 1 }] })
  }, { context })
  const loaders = await loadModule('../src/features/personal/loaders.js', { 'progress/api': progress }, context)
  const request = new Request('http://localhost/personal')
  const data = await loaders.personalLoader({ request })
  // Objects from the sandbox have its prototypes; compare their JSON.
  assert.equal(JSON.stringify(data), JSON.stringify({
    progress: { status: null, error: 'Progress is unavailable.' },
    history: { reports: [{ id: 1 }], error: null },
  }))
  assert.equal(signals.length, 2)
  assert.ok(signals.every(signal => signal === request.signal))
})

test('remaining progress names the next level', () => {
  const b1 = { code: 'B1', progress: 16, next_code: 'B2', next_name: 'Upper intermediate' }
  assert.equal(levelRemaining(b1), '84% to B2')
  assert.equal(levelRemaining(b1, { named: true }), '84% to B2 Upper intermediate')
  assert.equal(levelRemaining({ code: 'C2', progress: 40, next_code: null, next_name: null }), 'Top level reached')
  assert.equal(levelRemaining(null), '')
})

test('insights name the skills holding the level back and the strongest one', () => {
  const skill = (label, code, cefr) => ({ label, cefr, level: { code } })
  const skills = [
    skill('Grammar', 'B1', 3.19), skill('Vocabulary', 'B1', 3.72), skill('Naturalness', 'A2', 2.96),
    skill('Coherence', 'B1', 3.26), skill('Fluency', 'A2', 2.9), { label: 'Unscored', cefr: null, level: null },
  ]
  const { heldBack, strongest } = skillInsights(skills, { code: 'B1', value: 3.2 })
  assert.deepEqual(heldBack.map(item => item.label), ['Fluency', 'Naturalness'])
  assert.equal(strongest.label, 'Vocabulary')
  assert.equal(skillInsights(skills, { code: 'B1', value: 3.9 }).strongest, null, 'no skill above the overall level')
  assert.deepEqual(skillInsights([], { code: 'B1', value: 3 }), { heldBack: [], strongest: null })
  assert.deepEqual(skillInsights(skills, null), { heldBack: [], strongest: null })
})

test('progress through a level maps to a colour band from red to green', () => {
  assert.deepEqual([0, 4, 24, 25, 49, 50, 74, 75, 96, 100].map(progressBand),
    ['low', 'low', 'low', 'building', 'building', 'good', 'good', 'near', 'near', 'near'])
  assert.equal(progressBand(null), 'low')
})

test('the comparison lines up the overall level and each skill in the last two reports', () => {
  const scored = (value, skills, completed) => ({ completed_at: completed, level: { value }, skills })
  const reports = [
    scored(3.22, [{ key: 'grammar', label: 'Grammar', cefr: 3.19 }, { key: 'pronunciation', label: 'Pronunciation', cefr: 2.5 }], 'new'),
    { completed_at: 'unscored', level: null, skills: [] },
    scored(3.1, [{ key: 'grammar', label: 'Grammar', cefr: 3.0 }], 'old'),
    scored(2.5, [], 'older'),
  ]
  const comparison = reportComparison(reports)
  assert.equal(comparison.latest.completed_at, 'new')
  assert.equal(comparison.previous.completed_at, 'old', 'reports without a level are skipped')
  assert.deepEqual(comparison.rows, [
    { key: 'overall', label: 'Overall', previous: 3.1, latest: 3.22 },
    { key: 'grammar', label: 'Grammar', previous: 3.0, latest: 3.19 },
    { key: 'pronunciation', label: 'Pronunciation', previous: null, latest: 2.5 },
  ])
  assert.equal(reportComparison(reports.slice(0, 2)), null)
  assert.equal(reportComparison(undefined), null)
  assert.deepEqual([1, 3.22, 6.99, 7, null].map(cefrCode), ['A1', 'B1', 'C2', 'C2', null])
})

test('the comparison axis covers only the levels in use', () => {
  const row = (previous, latest) => ({ previous, latest })
  assert.deepEqual(levelRange([row(2.96, 3.22), row(3.72, 3.7)]), [2, 4])
  assert.deepEqual(levelRange([row(3.0, 3.5)]), [3, 4])
  assert.deepEqual(levelRange([row(6.5, 6.99)]), [6, 7])
  assert.deepEqual(levelRange([row(null, 4.2)]), [4, 5])
  assert.deepEqual(levelRange([row(null, null)]), [1, 7])
})
