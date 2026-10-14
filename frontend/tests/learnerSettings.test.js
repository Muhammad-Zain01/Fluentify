import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createLearnerSettingsStore } from '../src/features/settings/learnerSettingsStore.js'

const record = (dailyGoal = 30) => ({ fullName: 'Zain', dailyGoal, difficulty: 'intermediate', voice: 'af_heart' })

test('learning settings load the database daily goal instead of a browser or fixed target', async () => {
  const store = createLearnerSettingsStore({ get: async () => record(15), patch: async () => {} })
  assert.equal(store.getSnapshot().settings, null)
  await store.load()
  assert.deepEqual(store.getSnapshot().settings, { fullName: 'Zain', dailyGoal: 15, difficulty: 'intermediate' })
})

test('a saved 15-minute goal is published only after the server confirms it and survives a reload', async () => {
  let saved = record()
  let confirm
  const calls = []
  const store = createLearnerSettingsStore({
    get: async () => saved,
    patch: fields => {
      calls.push(fields)
      return new Promise(resolve => { confirm = () => { saved = { ...saved, ...fields }; resolve(saved) } })
    },
  })
  await store.load()
  const saving = store.save({ dailyGoal: 15, microphone: 'usb', speechSpeed: 1.25 })
  await Promise.resolve()
  assert.equal(store.getSnapshot().saving, true)
  assert.equal(store.getSnapshot().settings.dailyGoal, 30)
  assert.deepEqual(calls, [{ dailyGoal: 15 }])
  confirm()
  assert.equal(await saving, true)
  assert.equal(store.getSnapshot().settings.dailyGoal, 15)
  await store.load()
  assert.equal(store.getSnapshot().settings.dailyGoal, 15)
})

test('rapid goal edits save in order and failed requests do not block subsequent saves', async () => {
  let saved = record()
  let confirm
  const calls = []
  const store = createLearnerSettingsStore({
    get: async () => saved,
    patch: fields => {
      calls.push(fields.dailyGoal)
      if (fields.dailyGoal === 10) return Promise.reject(new Error('Database unavailable.'))
      if (fields.dailyGoal === 15) return new Promise(resolve => { confirm = () => { saved = { ...saved, ...fields }; resolve(saved) } })
      saved = { ...saved, ...fields }
      return Promise.resolve(saved)
    },
  })
  await store.load()
  const first = store.save({ dailyGoal: 15 })
  const second = store.save({ dailyGoal: 20 })
  await Promise.resolve()
  assert.deepEqual(calls, [15])
  confirm()
  await first
  await second
  assert.deepEqual(calls, [15, 20])
  assert.equal(store.getSnapshot().settings.dailyGoal, 20)
  assert.equal(await store.save({ dailyGoal: 10 }), false)
  assert.equal(store.getSnapshot().settings.dailyGoal, 20)
  assert.match(store.getSnapshot().error, /Database unavailable/)
  assert.equal(await store.save({ dailyGoal: 30 }), true)
  assert.equal(store.getSnapshot().settings.dailyGoal, 30)
  assert.equal(store.getSnapshot().error, null)
})

test('settings and practice subscribers share confirmed updates and refreshes', async () => {
  let goal = 15
  const store = createLearnerSettingsStore({
    get: async () => record(goal), patch: async fields => { goal = fields.dailyGoal; return record(goal) },
  })
  const settingsView = [], practiceView = []
  const detach = store.subscribe(() => settingsView.push(store.getSnapshot().settings?.dailyGoal))
  store.subscribe(() => practiceView.push(store.getSnapshot().settings?.dailyGoal))
  await store.load()
  await store.save({ dailyGoal: 20 })
  assert.equal(settingsView.at(-1), 20)
  assert.equal(practiceView.at(-1), 20)
  detach()
  goal = 45
  await store.load()
  assert.equal(settingsView.at(-1), 20)
  assert.equal(practiceView.at(-1), 45)
})

test('bad or unavailable server settings show an error instead of inventing a goal', async () => {
  for (const get of [async () => ({ dailyGoal: 15 }), async () => record(17), async () => { throw new Error('Offline') }]) {
    const store = createLearnerSettingsStore({ get, patch: async () => {} })
    assert.equal(await store.load(), false)
    assert.equal(store.getSnapshot().settings, null)
    assert.ok(store.getSnapshot().error)
    assert.equal(store.getSnapshot().loading, false)
  }
})

test('concurrent readers share one load request', async () => {
  let resolve
  let calls = 0
  const store = createLearnerSettingsStore({ get: () => { calls++; return new Promise(done => { resolve = done }) }, patch: async () => {} })
  const first = store.load()
  const second = store.load()
  assert.equal(first, second)
  await Promise.resolve()
  resolve(record(15))
  await Promise.all([first, second])
  assert.equal(calls, 1)
})
