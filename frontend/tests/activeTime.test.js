import assert from 'node:assert/strict'
import { test } from 'node:test'
import { ActiveTime, ActiveTimeSync, ConfirmedSpeechTime, MediaPlaybackTime, formatActiveTime } from '../src/features/voice/activeTime.js'
import { PcmPlayer } from '../src/features/voice/pcmPlayer.js'

function fixture({ storage = new Map(), saved = 60, enabled = true } = {}) {
  const sent = [], warnings = [], timers = new Map()
  let nextTimer = 0
  const cache = storage instanceof Map ? {
    getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value),
  } : storage
  const sync = new ActiveTimeSync({ send: (type, fields) => sent.push({ type, ...fields }), storage: cache,
    onWarning: warning => warnings.push(warning), setTimer: (callback, delay) => { timers.set(++nextTimer, { callback, delay }); return nextTimer },
    clearTimer: id => timers.delete(id) })
  const ready = { session_id: 'socket', database_session_id: 'durable', duration_seconds: saved, capabilities: { active_time: enabled } }
  sync.ready(ready)
  const ack = total => sync.acknowledge({ ...ready, duration_seconds: total })
  const fire = () => { const [id, timer] = timers.entries().next().value; timers.delete(id); timer.callback(); return timer.delay }
  return { sync, sent, warnings, storage, ready, ack, fire, timers }
}

test('active intervals exclude thinking, preserve fractions and merge overlaps once', () => {
  const clock = new ActiveTime()
  clock.add(0, 40000)
  clock.add(70000, 90000)
  assert.equal(clock.seconds, 60)
  clock.add(30000, 80000)
  assert.equal(clock.seconds, 90)
  clock.add(0, 40000)
  assert.equal(clock.seconds, 90)
  for (let i = 0; i < 10; i++) clock.add(100000 + i * 1000, 100120 + i * 1000)
  assert.ok(Math.abs(clock.seconds - 91.2) < 0.00001)
  assert.equal(formatActiveTime(clock.seconds), '1:31')
  clock.advance(95)
  assert.ok(Math.abs(clock.seconds - 95.2) < 0.00001)
})

test('VAD timing includes tentative initial frames only after confirmation and excludes silence/noise', () => {
  const clock = new ActiveTime()
  const speech = new ConfirmedSpeechTime((a, b) => clock.add(a, b))
  speech.frame({ isSpeech: 0.9 }, new Float32Array(512), { start: 0, end: 32 })
  speech.frame({ isSpeech: 0.1 }, new Float32Array(512), { start: 32, end: 64 })
  assert.equal(clock.seconds, 0)
  speech.reset() // rejected VAD misfire
  assert.equal(clock.seconds, 0)
  for (let i = 0; i < 12; i++) speech.frame({ isSpeech: 0.9 }, new Float32Array(512), { start: 1000 + i * 32, end: 1032 + i * 32 })
  speech.confirm()
  speech.confirm()
  assert.equal(clock.seconds, 0.384)
  speech.frame({ isSpeech: 0.1 }, new Float32Array(12800), { start: 1384, end: 2184 })
  assert.equal(clock.seconds, 0.384)
  speech.frame({ isSpeech: 0.9 }, new Float32Array(512), { start: 2184, end: 2216 })
  speech.reset() // mute/cancel/end keeps already-confirmed practice
  assert.ok(Math.abs(clock.seconds - 0.416) < 0.00001)
})

test('coalesced retries are cumulative, bounded, and ignore stale socket/session acknowledgements', () => {
  const { sync, sent, ack, ready, fire, timers } = fixture()
  sync.add(0, 5000)
  sync.checkpoint()
  sync.add(6000, 9000)
  sync.checkpoint()
  assert.deepEqual(sent.map(x => x.duration_seconds), [65])
  sync.acknowledge({ ...ready, session_id: 'obsolete', duration_seconds: 65 })
  sync.acknowledge({ ...ready, database_session_id: 'another', duration_seconds: 65 })
  assert.equal(sync.saved, 60)
  assert.equal(fire(), 5000)
  assert.deepEqual(sent.map(x => x.duration_seconds), [65, 68])
  ack(65) // acknowledgement from the prior attempt cannot release 68
  assert.equal(sync.inFlight, 68)
  ack(68)
  assert.equal(sync.inFlight, null)
  assert.equal(timers.size, 0)
  for (let i = 0; i < 10; i++) { sync.add(10000 + i * 2000, 11000 + i * 2000); sync.checkpoint(); assert.ok(fire() <= 30000) }
  sync.detach()
  assert.equal(timers.size, 0)
})

test('storage failure, capability gating, disconnect and local recovery never add totals twice', () => {
  const first = fixture()
  first.sync.add(0, 5500)
  first.sync.checkpoint()
  first.sync.detach()
  first.sync.add(6000, 300000) // no offline practice
  const recovered = fixture({ storage: first.storage, saved: 62 })
  assert.equal(recovered.sync.clock.seconds, 65.5)
  assert.equal(recovered.sent[0].duration_seconds, 65)
  recovered.sync.add(400000, 400600)
  recovered.ack(65)
  assert.ok(Math.abs(recovered.sync.clock.seconds - 66.1) < 0.00001)
  assert.equal(recovered.sent.at(-1).duration_seconds, 66)
  recovered.sync.detach()
  recovered.sync.ready({ ...recovered.ready, duration_seconds: 66 })
  assert.ok(Math.abs(recovered.sync.clock.seconds - 66.1) < 0.00001)
  recovered.sync.ready({ ...recovered.ready, database_session_id: 'new', duration_seconds: 0 })
  assert.equal(recovered.sync.clock.seconds, 0)
  const blocked = fixture({ enabled: false })
  blocked.sync.add(0, 5000)
  blocked.sync.checkpoint()
  assert.equal(blocked.sent.length, 0)
  const unavailable = fixture({ storage: { getItem() { throw Error() }, setItem() { throw Error() } } })
  unavailable.sync.add(0, 1500)
  unavailable.sync.checkpoint()
  unavailable.sync.detach()
  unavailable.sync.ready({ ...unavailable.ready, duration_seconds: 60 })
  assert.equal(unavailable.sync.clock.seconds, 61.5)
  unavailable.sync.detach()
})

test('database failures retain pending progress; losing writer ownership stops measurement', () => {
  const { sync, ready, ack, sent, fire } = fixture()
  sync.add(0, 5000)
  sync.checkpoint()
  sync.error({ ...ready, code: 'database', message: 'Retry' })
  sync.add(6000, 7100)
  fire()
  assert.equal(sent.at(-1).duration_seconds, 66)
  ack(66)
  sync.error({ ...ready, code: 'writer_lost' })
  sync.add(8000, 10000)
  assert.ok(Math.abs(sync.clock.seconds - 66.1) < 0.00001)
  assert.equal(sync.enabled, false)
})

test('media playback counts elapsed audible intervals, buffering and seeks never jump totals', () => {
  const audio = new EventTarget()
  const clock = new ActiveTime()
  let now = 0, boundaries = 0
  const media = new MediaPlaybackTime(audio, (a, b) => clock.add(a, b), () => boundaries++, () => now)
  now = 5000 // blocked autoplay: no playing event
  media.sample()
  assert.equal(clock.seconds, 0)
  audio.dispatchEvent(new Event('playing'))
  now = 6000
  media.sample()
  audio.dispatchEvent(new Event('waiting'))
  now = 12000
  media.sample()
  assert.equal(clock.seconds, 1)
  audio.dispatchEvent(new Event('playing'))
  now = 13000
  audio.currentTime = 120
  audio.dispatchEvent(new Event('seeking'))
  now = 14000
  audio.dispatchEvent(new Event('playing'))
  now = 14500
  audio.dispatchEvent(new Event('pause'))
  now = 18000
  media.dispose()
  audio.dispatchEvent(new Event('playing'))
  now = 19000
  media.sample()
  assert.equal(clock.seconds, 2.5)
  assert.ok(boundaries >= 3)
})

test('PCM timing excludes scheduled future audio, gaps and suspension, and keeps partial interruption', () => {
  const clock = new ActiveTime()
  let wall = 0
  const context = new EventTarget()
  Object.assign(context, { currentTime: 0, state: 'running', destination: {},
    createBuffer: (_channels, length, rate) => ({ duration: length / rate, getChannelData: () => new Float32Array(length) }),
    createBufferSource: () => ({ connect() {}, disconnect() {}, start() {}, stop() {} }),
  })
  const player = new PcmPlayer(context, { onStarted() {}, onEnded() {}, now: () => wall, onInterval: (a, b) => clock.add(a, b) })
  player.append(new ArrayBuffer(48000), 24000)
  assert.equal(clock.seconds, 0)
  context.currentTime = 0.52; wall = 520; player.sample()
  assert.equal(clock.seconds, 0.5)
  context.state = 'suspended'; context.dispatchEvent(new Event('statechange'))
  wall = 10520; player.sample()
  assert.equal(clock.seconds, 0.5)
  context.state = 'running'; context.dispatchEvent(new Event('statechange'))
  context.currentTime = 2; wall = 12000; player.sample()
  assert.equal(clock.seconds, 1)
  player.append(new ArrayBuffer(48000), 24000) // underrun, starts at 2.02
  context.currentTime = 2.27; wall = 12270
  player.stop()
  assert.ok(Math.abs(clock.seconds - 1.25) < 0.00001)
  context.currentTime = 10; wall = 20000; player.sample()
  assert.ok(Math.abs(clock.seconds - 1.25) < 0.00001)
})

test('PCM totals remain exact when refresh callbacks jitter against the audio clock', () => {
  const clock = new ActiveTime()
  let wall = 0
  const context = { currentTime: 0, state: 'running', destination: {},
    createBuffer: (_channels, length, rate) => ({ duration: length / rate, getChannelData: () => new Float32Array(length) }),
    createBufferSource: () => ({ connect() {}, disconnect() {}, start() {}, stop() {} }),
  }
  const player = new PcmPlayer(context, { onStarted() {}, onEnded() {}, now: () => wall, onInterval: (a, b) => clock.add(a, b) })
  player.append(new ArrayBuffer(48000), 24000)
  for (let i = 1; i <= 51; i++) {
    context.currentTime = i * 0.02
    wall = i * 20 + (i % 3) * 8
    player.sample()
  }
  player.stop()
  assert.equal(clock.seconds, 1)
})
