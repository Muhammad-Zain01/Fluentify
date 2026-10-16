import assert from 'node:assert/strict'
import { test } from 'node:test'
import { filterSessions, formatDuration, formatSessionDate, sessionDate, sessionTitle, summarizeSessions, weeklyActivity } from '../src/features/sessions/presentation.js'
import { appTheme, chartDimensions, chatDimensions, shellDimensions } from '../src/theme/designSystem.js'

const now = new Date(2026, 9, 14, 12)
const sessions = [
  { id: 'one', title: '  Travel practice  ', status: 'active', message_count: 3, created_at: new Date(2026, 9, 14, 10).toISOString() },
  { id: 'two', title: null, status: 'completed', message_count: 4, created_at: new Date(2026, 9, 12, 0).toISOString() },
  { id: 'three', title: 'Job interview', summary: 'Answered questions about a nursing role.', status: 'completed', message_count: 2, created_at: new Date(2026, 9, 11, 23, 59).toISOString() },
  { id: 'four', title: 'Future session', status: 'active', message_count: 0, created_at: new Date(2026, 9, 15, 10).toISOString() },
]

test('summaries count real records and use local Monday boundaries, excluding future dates', () => {
  assert.deepEqual(summarizeSessions(sessions, now), { total: 4, messages: 9, thisWeek: 2 })
  assert.deepEqual(summarizeSessions([], now), { total: 0, messages: 0, thisWeek: 0 })
})

test('weekly activity uses local calendar days and excludes future records', () => {
  const activity = weeklyActivity(sessions, now)
  assert.equal(activity.length, 7)
  assert.deepEqual(activity.map(day => day.count), [0, 0, 0, 1, 1, 0, 1])
  assert.equal(new Set(activity.map(day => day.key)).size, 7)
})

test('search and date filters combine without mutating original records', () => {
  assert.equal(sessionTitle(sessions[0]), 'Travel practice')
  assert.equal(sessionTitle(sessions[1]), 'Untitled session')
  assert.equal(filterSessions(sessions, { query: ' TRAVEL ' })[0].id, 'one')
  assert.equal(filterSessions(sessions, { query: 'two' })[0].id, 'two')
  assert.equal(filterSessions(sessions, { query: 'untitled' })[0].id, 'two')
  const range = [new Date(2026, 9, 12, 0), new Date(2026, 9, 14, 23, 59, 59, 999)]
  assert.deepEqual(filterSessions(sessions, { range }).map(session => session.id), ['one', 'two'])
  assert.equal(filterSessions(sessions, { query: 'missing' }).length, 0)
  assert.equal(filterSessions(sessions, { query: 'nursing' })[0].id, 'three')
  assert.equal(sessions.length, 4)
})

test('missing durations are not fabricated; legitimate zero and longer durations format correctly', () => {
  assert.equal(formatDuration(null), 'Not recorded')
  assert.equal(formatDuration(undefined), 'Not recorded')
  assert.equal(formatDuration(-1), 'Not recorded')
  assert.equal(formatDuration(NaN), 'Not recorded')
  assert.equal(formatDuration(0), '0 sec')
  assert.equal(formatDuration(59), '59 sec')
  assert.equal(formatDuration(60), '1 min')
  assert.equal(formatDuration(186), '3 min 6 sec')
})

test('invalid dates have a safe display and do not match date filters', () => {
  assert.equal(sessionDate(null), null)
  assert.equal(sessionDate('bad date'), null)
  assert.deepEqual(formatSessionDate('invalid'), { date: 'Not available', time: '' })
  assert.equal(filterSessions([{ ...sessions[0], created_at: 'invalid' }], { range: [new Date(0), now] }).length, 0)
})

test('theme centralizes shell, component and brand settings', () => {
  assert.equal(appTheme.token.colorPrimary, '#0066ff')
  assert.equal(appTheme.components.Layout.headerHeight, shellDimensions.header)
  assert.equal(appTheme.components.Menu.collapsedWidth, shellDimensions.collapsedSidebar)
  assert.equal(appTheme.components.Layout.siderBg, appTheme.token.colorBgContainer)
  assert.equal(appTheme.token.paddingXL, appTheme.token.padding * 1.5)
  assert.match(appTheme.token.fontFamily, /^Poppins,/)
  assert.equal(appTheme.token.fontSize, 13)
  assert.equal(appTheme.token.fontSizeHeading1, 24)
  assert.equal(appTheme.components.Statistic.contentFontSize, 24)
  assert.equal(appTheme.token.controlHeightLG, 44)
  assert.equal(chartDimensions.plotHeight, 180)
  assert.equal(chatDimensions.width, 920)
  assert.equal(chatDimensions.height, 720)
})
