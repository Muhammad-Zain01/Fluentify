import assert from 'node:assert/strict'
import { test } from 'node:test'
import { readFile } from 'node:fs/promises'
import vm from 'node:vm'
import { PROTOCOL_VERSION, HEADER_SIZE, decodeReply, encodeRecording, pcmWav, speechWav } from '../src/features/voice/voiceProtocol.js'
import { PcmPlayer } from '../src/features/voice/pcmPlayer.js'
import * as activeTime from '../src/features/voice/activeTime.js'
import * as micGain from '../src/features/voice/micGain.js'
import * as replyParts from '../src/features/voice/replyParts.js'
import * as suggestions from '../src/features/vocabulary/suggestions.js'

const id = '12345678-1234-1234-1234-123456789abc'
const delay = ms => new Promise(resolve => setTimeout(resolve, ms))

async function waitForCaptures(app, expectedCount = 1) {
  for (let attempt = 0; attempt < 100; attempt++) {
    const captures = app.sent.filter(value => typeof value === 'string')
      .map(value => JSON.parse(value)).filter(value => value.type === 'capture.start')
    if (captures.length >= expectedCount) return captures
    await delay(25)
  }
  assert.fail(`Timed out waiting for ${expectedCount} capture request(s).`)
}

function replyFrame(pcm, sequence = 0, turnId = id) {
  const frame = encodeRecording(turnId, pcm)
  const view = new DataView(frame)
  view.setUint8(1, 3)
  view.setBigUint64(18, BigInt(sequence))
  return frame
}

class AudioContext {
  constructor() { this.state = 'running'; this.destination = {}; this.sources = [] }
  get currentTime() { return performance.now() / 1000 }
  async resume() { this.state = 'running' }
  async close() { this.state = 'closed' }
  createBuffer(channels, length, rate) {
    assert.equal(channels, 1)
    const samples = new Float32Array(length)
    return { duration: length / rate, getChannelData: () => samples }
  }
  createBufferSource() {
    const source = {
      connect() {}, disconnect() {}, stop() { clearTimeout(this.timer) },
      start(when) { this.timer = setTimeout(() => this.onended?.(), Math.max(0, (when + this.buffer.duration - performance.now() / 1000) * 1000)) },
    }
    this.sources.push(source)
    return source
  }
}

test('recording header matches backend network-endian protocol', () => {
  const frame = encodeRecording(id, new Uint8Array([7, 8, 9]).buffer)
  const view = new DataView(frame)
  assert.equal(frame.byteLength, HEADER_SIZE + 3)
  assert.equal(view.getUint8(0), PROTOCOL_VERSION)
  assert.equal(view.getUint8(1), 2)
  assert.equal(view.getUint32(34), 3)
  assert.equal(view.getBigUint64(18), 0n)
})

test('reply decoder extracts PCM without the binary header', () => {
  const result = decodeReply(replyFrame(new Uint8Array([0, 1, 2, 3]).buffer))
  assert.equal(result.turnId, id)
  assert.deepEqual([...new Uint8Array(result.pcm)], [0, 1, 2, 3])
  assert.throws(() => decodeReply(new ArrayBuffer(1)), /Incomplete/)
})

test('replay has one valid WAV header and complete PCM', async () => {
  const wav = pcmWav([new Uint8Array([1, 0]).buffer, new Uint8Array([2, 0]).buffer], 24000)
  const buffer = await wav.arrayBuffer()
  const view = new DataView(buffer)
  assert.equal(buffer.byteLength, 48)
  assert.equal(view.getUint32(24, true), 24000)
  assert.equal(view.getUint32(40, true), 4)
  assert.deepEqual([...new Uint8Array(buffer, 44)], [1, 0, 2, 0])
})

test('short reply drains after end-of-generation; cancellation prevents callbacks', async () => {
  const context = new AudioContext()
  const events = []
  const player = new PcmPlayer(context, { onStarted: () => events.push('started'), onEnded: () => events.push('ended') })
  player.append(new ArrayBuffer(480), 24000)
  assert.deepEqual(events, [])
  player.end()
  assert.deepEqual(events, [])
  await delay(60)
  assert.deepEqual(events, ['started', 'ended'])
  const cancelled = new PcmPlayer(context, { onStarted: () => events.push('bad'), onEnded: () => events.push('bad') })
  cancelled.append(new ArrayBuffer(480), 24000)
  cancelled.end()
  cancelled.stop()
  await delay(60)
  assert.deepEqual(events, ['started', 'ended'])
})

async function loadHook({ microphoneError, detectorGate, replayError, databaseSessionId, history,
  activeTimeEnabled = true, savedDuration = 0, autoAck = true, storage, resetError = false,
  resetAck = true, resetWaitMs = 5000 } = {}) {
  const states = []
  const refs = []
  let effects = []
  const sent = []
  const sockets = []
  const detectors = []
  const audios = []
  class Audio {
    constructor() { audios.push(this); this.listeners = new Map() }
    addEventListener(name, listener) { this.listeners.set(name, listener) }
    removeEventListener(name) { this.listeners.delete(name) }
    pause() { this.paused = true; this.listeners.get('pause')?.() }
    play() {
      if (replayError) return Promise.reject(new Error(replayError))
      this.listeners.get('playing')?.()
      return Promise.resolve()
    }
  }
  let stoppedTracks = 0
  class WebSocket {
    static OPEN = 1
    constructor() { this.readyState = 1; sockets.push(this); queueMicrotask(() => this.onopen?.()) }
    send(data) {
      sent.push(data)
      const payload = typeof data === 'string' ? JSON.parse(data) : null
      if (payload?.type === 'session.start') {
        queueMicrotask(() => this.receive({ type: 'session.ready', protocol_version: 1, session_id: 'session', resume_token: 'resume',
          database_session_id: databaseSessionId ?? id, duration_seconds: savedDuration,
          history, output: { sample_rate: 24000 }, capabilities: { batch_stt: true, active_time: activeTimeEnabled } }))
      } else if (payload?.type === 'session.duration.update' && autoAck) {
        queueMicrotask(() => this.receive({ ...payload, type: 'session.duration.saved' }))
      } else if (payload?.type === 'session.reset' && activeTimeEnabled) {
        if (!resetAck) return
        queueMicrotask(() => {
          if (resetError) { this.receive({ ...payload, type: 'session.duration.error', code: 'database', message: 'Save failed' }); return }
          this.receive({ ...payload, type: 'session.duration.saved', final: true, action: 'session.reset' })
          this.receive({ type: 'session.ready', protocol_version: 1, session_id: 'session', resume_token: 'new-resume',
            database_session_id: 'new-session', duration_seconds: 0, output: { sample_rate: 24000 }, capabilities: { batch_stt: true, active_time: true } })
        })
      }
    }
    receive(payload) { this.onmessage?.({ data: payload instanceof ArrayBuffer ? payload : JSON.stringify(payload) }) }
    close() { this.readyState = 3; queueMicrotask(() => this.onclose?.()) }
  }
  const context = vm.createContext({ window: { AudioContext, MediaRecorder: function () {}, localStorage: storage }, WebSocket, Audio,
    navigator: { mediaDevices: { getUserMedia: async () => { if (microphoneError) throw microphoneError; return { getTracks: () => [{ stop: () => { stoppedTracks++ } }] } } } },
    URL, Blob, crypto, performance, console, setTimeout, clearTimeout, setInterval, clearInterval, ArrayBuffer, DataView, Float32Array })
  const react = new vm.SyntheticModule(['useState', 'useRef', 'useEffect'], function () {
    this.setExport('useState', initial => { const index = states.length; states.push(initial); return [initial, value => { states[index] = typeof value === 'function' ? value(states[index]) : value }] })
    this.setExport('useRef', initial => { const ref = { current: initial }; refs.push(ref); return ref })
    this.setExport('useEffect', fn => { effects.push(fn()) })
  }, { context })
  const protocol = new vm.SyntheticModule(['PROTOCOL_VERSION', 'decodeReply', 'encodeRecording', 'pcmWav', 'speechWav'], function () {
    for (const [name, value] of Object.entries({ PROTOCOL_VERSION, decodeReply, encodeRecording, pcmWav, speechWav })) this.setExport(name, value)
  }, { context })
  const player = new vm.SyntheticModule(['PcmPlayer'], function () { this.setExport('PcmPlayer', PcmPlayer) }, { context })
  const detector = new vm.SyntheticModule(['createVoiceDetector'], function () {
    this.setExport('createVoiceDetector', async options => {
      const instance = { options, destroyed: false, suppression: [], setSuppressed: async value => { instance.suppression.push(value) }, destroy: async () => { instance.destroyed = true } }
      detectors.push(instance)
      if (detectorGate) await detectorGate
      return instance
    })
  }, { context })
  const client = new vm.SyntheticModule(['API_URL'], function () { this.setExport('API_URL', 'http://localhost:8000') }, { context })
  const timing = new vm.SyntheticModule(Object.keys(activeTime), function () {
    for (const [name, value] of Object.entries(activeTime)) this.setExport(name, value)
  }, { context })
  const gainModule = new vm.SyntheticModule(Object.keys(micGain), function () {
    for (const [name, value] of Object.entries(micGain)) this.setExport(name, value)
  }, { context })
  const partsModule = new vm.SyntheticModule(Object.keys(replyParts), function () {
    for (const [name, value] of Object.entries(replyParts)) this.setExport(name, value)
  }, { context })
  const suggestionsModule = new vm.SyntheticModule(Object.keys(suggestions), function () {
    for (const [name, value] of Object.entries(suggestions)) this.setExport(name, value)
  }, { context })
  // The app waits 5s before sending; tests keep a 2s countdown so they run quickly.
  const source = (await readFile(new URL('../src/features/voice/useVoiceChat.js', import.meta.url), 'utf8'))
    .replace(/const SILENCE_CONFIRMATION_MS = \d+/, 'const SILENCE_CONFIRMATION_MS = 2000')
    .replace('}, 5000)', `}, ${resetWaitMs})`)
  // useState calls are recorded in declaration order; map names so tests survive new state.
  const stateNames = [...source.matchAll(/const \[(\w+), \w+\] = useState\(/g)].map(match => match[1])
  const module = new vm.SourceTextModule(source, {
    context, initializeImportMeta: meta => { meta.env = {} },
  })
  await module.link(specifier => specifier === 'react' ? react : specifier.includes('apiClient') ? client : specifier.includes('activeTime') ? timing : specifier.includes('replyParts') ? partsModule : specifier.includes('suggestions') ? suggestionsModule : specifier.includes('pcmPlayer') ? player : specifier.includes('micGain') ? gainModule : specifier.includes('voiceDetector') ? detector : protocol)
  await module.evaluate()
  const notices = []
  const notify = Object.fromEntries(['info', 'warning'].map(key => [key, message => notices.push(message)]))
  const hook = module.namespace.default(notify, databaseSessionId)
  const state = name => {
    const index = stateNames.indexOf(name)
    if (index < 0) throw new Error(`Unknown hook state: ${name}`)
    return states[index]
  }
  return { hook, states, state, sockets, sent, notices, detectors, audios, get stoppedTracks() { return stoppedTracks }, cleanup: () => effects.forEach(fn => fn?.()) }
}

test('vocabulary regeneration refreshes words and clears loading on completion', async () => {
  const app = await loadHook()
  try {
    await app.hook.regenerateVocabulary()
    await app.hook.regenerateVocabulary()
    const commands = app.sent.filter(value => typeof value === 'string').map(value => JSON.parse(value))
    assert.equal(commands.filter(value => value.type === 'vocabulary.regenerate').length, 1)
    assert.equal(app.state('vocabularyRegenerating'), true)
    const ws = app.sockets[0]
    ws.receive({ type: 'vocabulary.regeneration', status: 'running' })
    ws.receive({ type: 'vocabulary.suggestions', scenario: 'Travel', items: [
      { id, term: 'layover', item_type: 'word', definition: 'A stop between flights', example: 'I had a long layover.' },
    ] })
    ws.receive({ type: 'vocabulary.regeneration', status: 'completed' })
    assert.equal(app.state('vocabularyRegenerating'), false)
    assert.equal(app.state('vocabularyNotice'), null)
    assert.equal(app.state('vocabulary').items[0].term, 'layover')
    assert.equal(commands.some(value => value.type === 'user.text' || value.type === 'capture.start'), false)
  } finally { app.cleanup() }
})

test('vocabulary regeneration retains words on empty results, errors and disconnection', async () => {
  const app = await loadHook()
  try {
    await app.hook.regenerateVocabulary()
    const ws = app.sockets[0]
    ws.receive({ type: 'vocabulary.suggestions', items: [
      { id, term: 'delay', item_type: 'word', definition: 'Something happens later' },
    ] })
    for (const status of ['empty', 'error']) {
      ws.receive({ type: 'vocabulary.regeneration', status, message: 'Try again later.' })
      assert.equal(app.state('vocabularyRegenerating'), false)
      assert.equal(app.state('vocabularyNotice').type, status === 'error' ? 'error' : 'info')
      assert.equal(app.state('vocabulary').items[0].term, 'delay')
      await app.hook.regenerateVocabulary()
    }
    ws.close()
    await delay(0)
    assert.equal(app.state('vocabularyRegenerating'), false)
    assert.match(app.state('vocabularyNotice').message, /interrupted/)
    assert.equal(app.state('vocabulary').items[0].term, 'delay')
  } finally { app.cleanup() }
})

test('frontend sends handshake then user.text, renders streamed speech and preserves replay', async () => {
  const app = await loadHook()
  try {
    assert.equal(await app.hook.sendText('Hello'), true)
    const sent = app.sent.filter(x => typeof x === 'string').map(x => JSON.parse(x))
    assert.equal(sent[0].type, 'session.start')
    assert.equal(sent[1].type, 'user.text')
    const ws = app.sockets[0]
    ws.receive({ type: 'turn.started', turn_id: id })
    ws.receive({ type: 'assistant.text.delta', turn_id: id, text: 'Hello there.' })
    assert.equal(app.states[0].at(-1).text, '')
    ws.receive({ type: 'audio.start', turn_id: id, sample_rate: 24000 })
    ws.receive(replyFrame(new ArrayBuffer(480)))
    ws.receive({ type: 'audio.end', turn_id: id })
    ws.receive({ type: 'turn.completed', turn_id: id })
    await delay(70)
    assert.equal(app.states[0].at(-1).text, 'Hello there.')
    assert.equal(app.states[0].at(-1).audio.length, 1)
    assert.equal(app.states[2], 'ready')
    assert.ok(app.sent.some(x => typeof x === 'string' && JSON.parse(x).type === 'playback.started'))
  } finally { app.cleanup() }
})

test('stop audio works before streaming finishes, retains replay, and permits the next message', async () => {
  const app = await loadHook()
  try {
    await app.hook.sendText('Hello')
    const ws = app.sockets[0]
    ws.receive({ type: 'turn.started', turn_id: id })
    ws.receive({ type: 'assistant.text.delta', turn_id: id, text: 'Here is an explanation.' })
    ws.receive(replyFrame(new ArrayBuffer(48000)))
    await delay(50)
    assert.equal(app.state('playingId'), id)
    assert.equal(app.state('messages').at(-1).audio.length, 0, 'the full audio is not downloaded yet')
    app.hook.stopSpeaking(id)
    assert.equal(app.state('playingId'), null)
    assert.equal(app.state('status'), 'ready')
    const reply = app.state('messages').at(-1)
    assert.equal(reply.text, 'Here is an explanation.')
    assert.equal(reply.incomplete, true)
    assert.equal(reply.audio.length, 1, 'received speech remains available for replay')
    const commands = app.sent.filter(value => typeof value === 'string').map(value => JSON.parse(value))
    assert.ok(commands.some(value => value.type === 'turn.cancel' && value.turn_id === id))
    ws.receive(replyFrame(new ArrayBuffer(48000), 1))
    ws.receive({ type: 'assistant.text.delta', turn_id: id, text: 'Late text.' })
    ws.receive({ type: 'turn.cancelled', turn_id: id })
    assert.equal(app.state('playingId'), null)
    assert.equal(app.state('messages').at(-1).text, reply.text)
    assert.equal(app.state('error'), '')
    assert.equal(await app.hook.sendText('Let us continue.'), true)
    const nextId = '22345678-1234-1234-1234-123456789abc'
    ws.receive({ type: 'turn.started', turn_id: nextId })
    ws.receive({ type: 'assistant.text.delta', turn_id: nextId, text: 'What would you like to practise?' })
    ws.receive(replyFrame(new ArrayBuffer(48000), 0, nextId))
    await delay(50)
    assert.equal(app.state('playingId'), nextId, 'future replies still play automatically')
    app.hook.stopSpeaking(nextId)
  } finally { app.cleanup() }
})

test('stopping buffered audio preserves finished text and does not cancel a completed reply', async () => {
  for (const serverDone of [false, true]) {
    const app = await loadHook()
    try {
      await app.hook.sendText('Hello')
      const ws = app.sockets[0]
      ws.receive({ type: 'turn.started', turn_id: id })
      ws.receive({ type: 'assistant.text.done', turn_id: id, text: 'The complete explanation.' })
      ws.receive(replyFrame(new ArrayBuffer(48000)))
      if (serverDone) {
        ws.receive({ type: 'audio.end', turn_id: id })
        ws.receive({ type: 'turn.completed', turn_id: id })
      }
      await delay(50)
      app.hook.stopSpeaking('a-different-message')
      assert.equal(app.state('playingId'), id, 'a stale control cannot stop another message')
      app.hook.stopSpeaking(id)
      const reply = app.state('messages').at(-1)
      assert.equal(reply.text, 'The complete explanation.')
      assert.equal(reply.incomplete, undefined)
      assert.equal(reply.audio.length, 1)
      const cancelled = app.sent.filter(value => typeof value === 'string').map(value => JSON.parse(value))
        .some(value => value.type === 'turn.cancel')
      assert.equal(cancelled, !serverDone)
      await app.hook.replay(reply)
      assert.equal(app.state('playingId'), id)
      app.hook.stopSpeaking(id)
      assert.equal(app.audios[0].paused, true)
      assert.equal(app.state('status'), 'ready')
    } finally { app.cleanup() }
  }
})

test('stop audio releases the live microphone after the echo tail without changing manual mute', async () => {
  for (const manuallyMuted of [false, true]) {
    const app = await loadHook()
    try {
      await app.hook.startConversation()
      const ws = app.sockets[0]
      ws.receive({ type: 'turn.started', turn_id: id })
      ws.receive({ type: 'assistant.text.delta', turn_id: id, text: 'Let us practise this together.' })
      ws.receive(replyFrame(new ArrayBuffer(48000)))
      await delay(50)
      if (manuallyMuted) app.hook.toggleMute()
      app.hook.stopSpeaking(id)
      assert.equal(app.state('recording'), true)
      assert.equal(app.state('micHeld'), false)
      assert.equal(app.state('muted'), manuallyMuted)
      await delay(550)
      assert.equal(app.state('status'), manuallyMuted ? 'muted' : 'listening')
      assert.equal(app.detectors[0].suppression.at(-1), manuallyMuted)
      if (!manuallyMuted) {
        const vad = app.detectors[0].options
        vad.onSpeechRealStart()
        await vad.onSpeechEnd(new Float32Array(8000))
        app.hook.sendPendingSpeechNow()
        await waitForCaptures(app)
      }
    } finally { app.cleanup() }
  }
})

test('frontend associates the voice socket with the pre-created database session', async () => {
  const app = await loadHook({ databaseSessionId: id })
  try {
    await app.hook.sendText('Hello')
    const handshake = app.sent.map(value => typeof value === 'string' ? JSON.parse(value) : null)
      .find(value => value?.type === 'session.start')
    assert.equal(handshake.database_session_id, id)
  } finally { app.cleanup() }
})

test('route cleanup disconnects without completing the persisted session', async () => {
  const app = await loadHook({ databaseSessionId: id })
  await app.hook.sendText('Hello')
  app.cleanup()
  assert.equal(app.sockets[0].readyState, 3)
  assert.equal(app.sent.some(value => typeof value === 'string' && JSON.parse(value).type === 'session.reset'), false)
})

test('explicit new conversation still resets the old backend session', async () => {
  const app = await loadHook({ databaseSessionId: id })
  try {
    await app.hook.sendText('Hello')
    assert.equal(await app.hook.reset(), true)
    assert.equal(app.sent.filter(value => typeof value === 'string' && JSON.parse(value).type === 'session.reset').length, 1)
    assert.equal(app.sockets[0].readyState, 1)
  } finally { app.cleanup() }
})

test('reset without active timing retains the conversation and asks for reconnection', async () => {
  const app = await loadHook({ activeTimeEnabled: false })
  try {
    await app.hook.sendText('Hello')
    assert.equal(await app.hook.reset(), false)
    assert.equal(app.sent.some(value => typeof value === 'string' && JSON.parse(value).type === 'session.reset'), false)
    assert.equal(app.sockets[0].readyState, 1)
    assert.match(app.state('durationWarning'), /Reconnect/)
  } finally { app.cleanup() }
})

test('a fresh chat restores database history before appending the new message', async () => {
  const app = await loadHook({ databaseSessionId: id, history: [
    { role: 'user', text: 'Earlier question' }, { role: 'assistant', text: 'Earlier reply' },
  ] })
  try {
    await app.hook.sendText('Next question')
    assert.equal(app.states[0].length, 3)
    assert.equal(app.states[0][0].text, 'Earlier question')
    assert.equal(app.states[0][1].text, 'Earlier reply')
    assert.equal(app.states[0][2].text, 'Next question')
    assert.equal(new Set(app.states[0].map(item => item.id)).size, 3)
    // Same mounted chat reconnects without duplicating its existing messages.
    app.sockets[0].close()
    await delay(0)
    await app.hook.sendText('Another question')
    assert.equal(app.states[0].length, 4)
  } finally { app.cleanup() }
})

test('microphone permission denial remains distinct from connection failure', async () => {
  const denied = new Error('Permission denied')
  denied.name = 'NotAllowedError'
  const app = await loadHook({ microphoneError: denied })
  try {
    await app.hook.startConversation()
    assert.match(app.states[4], /Allow microphone access/)
    assert.equal(app.states[1], 'connected')
  } finally { app.cleanup() }
})

test('VAD submits mono 16 kHz WAV automatically and keeps listening across turns', async () => {
  const app = await loadHook()
  try {
    await app.hook.startConversation()
    const vad = app.detectors[0].options
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array([0, 0.5, -0.5, 2, -2]))
    const capture = (await waitForCaptures(app))[0]
    assert.equal(capture.mime_type, 'audio/wav')
    const wav = new DataView(app.sent.find(x => x instanceof ArrayBuffer), HEADER_SIZE)
    assert.equal(wav.getUint32(24, true), 16000)
    assert.equal(wav.getUint16(22, true), 1)
    assert.equal(wav.getInt16(50, true), 32767)
    assert.equal(wav.getInt16(52, true), -32768)
    const ws = app.sockets[0]
    ws.receive({ type: 'turn.started', turn_id: id, input_id: capture.capture_id })
    ws.receive({ type: 'assistant.text.done', turn_id: id, text: 'How are you?' })
    ws.receive(replyFrame(new ArrayBuffer(480)))
    ws.receive({ type: 'audio.end', turn_id: id })
    ws.receive({ type: 'turn.completed', turn_id: id })
    await delay(600)
    // The microphone reopens by itself after the reply; the learner never has to unmute.
    assert.equal(app.states[2], 'listening')
    assert.equal(app.states[3], true)
    assert.equal(app.hook.muted, false)
    assert.equal(app.detectors[0].suppression.at(-1), false)
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array(8000))
    const captures = await waitForCaptures(app, 2)
    assert.equal(captures.length, 2)
    assert.notEqual(captures[0].capture_id, captures[1].capture_id)
    assert.equal(app.detectors.length, 1)
    app.hook.stopConversation()
    assert.equal(app.states[3], false)
    assert.equal(app.detectors[0].destroyed, true)
    assert.ok(app.stoppedTracks > 0)
  } finally { app.cleanup() }
})

test('silence confirmation can be cancelled before it submits audio', async () => {
  const app = await loadHook()
  try {
    await app.hook.startConversation()
    const vad = app.detectors[0].options
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array(8000))
    assert.equal(app.states[2], 'confirming')
    app.hook.cancelPendingSpeech()
    await delay(100)
    assert.equal(app.states[2], 'listening')
    assert.equal(app.sent.filter(value => value instanceof ArrayBuffer).length, 0)
  } finally { app.cleanup() }
})

test('pausing holds the heard speech through noise until Send now', async () => {
  const app = await loadHook()
  try {
    await app.hook.startConversation()
    const vad = app.detectors[0].options
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array([0.25, 0.5]))
    app.hook.pausePendingSpeech()
    assert.equal(app.state('status'), 'paused')
    assert.equal(app.state('silencePaused'), true)
    vad.onSpeechStart()
    vad.onVADMisfire()
    await delay(1500)
    assert.equal(app.state('silencePaused'), true)
    assert.equal(app.sent.filter(value => value instanceof ArrayBuffer).length, 0)
    app.hook.sendPendingSpeechNow()
    await waitForCaptures(app)
    assert.deepEqual(sentSpeechSamples(app), [8192, 16384])
  } finally { app.cleanup() }
})

function sentSpeechSamples(app) {
  const frame = app.sent.find(value => value instanceof ArrayBuffer)
  assert.ok(frame, 'A recording should have been sent')
  const wav = new DataView(frame, HEADER_SIZE)
  return Array.from({ length: wav.getUint32(40, true) / 2 }, (_, index) => wav.getInt16(44 + index * 2, true))
}

test('resuming during the countdown preserves all speech and waits for the final pause', async () => {
  const app = await loadHook()
  try {
    await app.hook.startConversation()
    const vad = app.detectors[0].options
    vad.onSpeechStart()
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array([0.25, 0.5]))
    assert.equal(app.state('status'), 'confirming')
    vad.onSpeechStart()
    vad.onSpeechRealStart()
    assert.equal(app.state('silenceCountdown'), 0)
    await delay(2100)
    assert.equal(app.sent.filter(value => value instanceof ArrayBuffer).length, 0)
    await vad.onSpeechEnd(new Float32Array([0.75]))
    vad.onSpeechStart()
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array([-0.5]))
    await waitForCaptures(app)
    assert.deepEqual(sentSpeechSamples(app), [8192, 16384, 24575, -16384])
    assert.equal(app.sent.filter(value => value instanceof ArrayBuffer).length, 1)
  } finally { app.cleanup() }
})

test('a noise misfire restarts the countdown without discarding recorded speech', async () => {
  const app = await loadHook()
  try {
    await app.hook.startConversation()
    const vad = app.detectors[0].options
    vad.onSpeechStart()
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array([0.25, 0.5]))
    vad.onSpeechStart()
    assert.equal(app.state('silenceCountdown'), 0)
    vad.onVADMisfire()
    assert.equal(app.state('status'), 'confirming')
    await waitForCaptures(app)
    assert.deepEqual(sentSpeechSamples(app), [8192, 16384])
  } finally { app.cleanup() }
})

test('cancel send discards the entire buffered message before a new message', async () => {
  const app = await loadHook()
  try {
    await app.hook.startConversation()
    const vad = app.detectors[0].options
    for (const sample of [0.25, 0.5]) {
      vad.onSpeechStart()
      vad.onSpeechRealStart()
      await vad.onSpeechEnd(new Float32Array([sample]))
    }
    app.hook.cancelPendingSpeech()
    await delay(2100)
    assert.equal(app.sent.filter(value => value instanceof ArrayBuffer).length, 0)
    vad.onSpeechStart()
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array([-0.5]))
    await waitForCaptures(app)
    assert.deepEqual(sentSpeechSamples(app), [-16384])
  } finally { app.cleanup() }
})

test('speaker echo cannot interrupt or submit during playback, generation gaps, or the echo tail', async () => {
  const app = await loadHook()
  try {
    await app.hook.startConversation()
    const vad = app.detectors[0].options
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array(8000))
    const capture = (await waitForCaptures(app))[0]
    const ws = app.sockets[0]
    ws.receive({ type: 'turn.started', turn_id: id, input_id: capture.capture_id })
    ws.receive({ type: 'assistant.text.delta', turn_id: id, text: 'Thanks for asking.' })
    ws.receive(replyFrame(new ArrayBuffer(24000)))
    await delay(30)
    assert.equal(app.states[2], 'speaking')
    const before = app.sent.length
    const echo = async () => {
      vad.onSpeechStart()
      vad.onSpeechRealStart()
      await vad.onSpeechEnd(new Float32Array(8000))
      app.hook.cancelPendingSpeech()
    }
    await echo()
    assert.equal(app.sent.length, before)
    assert.equal(app.states[0].at(-1).incomplete, undefined)
    // No audio playing now, but more TTS chunks may still be generated.
    await delay(550)
    await echo()
    assert.equal(app.sent.length, before)
    ws.receive({ type: 'audio.end', turn_id: id })
    ws.receive({ type: 'turn.completed', turn_id: id })
    const completedCount = app.sent.length
    assert.equal(app.states[2], 'resuming')
    await echo()
    assert.equal(app.sent.length, completedCount)
    await delay(550)
    assert.equal(app.states[2], 'listening')
    // A late end callback for a discarded segment must not send anything.
    await vad.onSpeechEnd(new Float32Array(8000))
    assert.equal(app.sent.length, completedCount)
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array(8000))
    await waitForCaptures(app, 2)
    assert.equal(app.sent.filter(x => x instanceof ArrayBuffer).length, 2)
    // Input is off from each sent message until the reply and its echo tail end; the learner's mute is untouched.
    assert.deepEqual(app.detectors[0].suppression, [true, true, false, true])
    assert.equal(app.states[4], '')
  } finally { app.cleanup() }
})

function recordingLengths(app) {
  return app.sent.filter(value => value instanceof ArrayBuffer).map(frame => new DataView(frame, HEADER_SIZE).getUint32(40, true) / 2)
}

function completeReply(app, inputId) {
  const ws = app.sockets[0]
  ws.receive({ type: 'turn.started', turn_id: id, input_id: inputId })
  ws.receive({ type: 'assistant.text.done', turn_id: id, text: 'A reply.' })
  ws.receive(replyFrame(new ArrayBuffer(480)))
  ws.receive({ type: 'audio.end', turn_id: id })
  ws.receive({ type: 'turn.completed', turn_id: id })
}

test('the microphone is muted from sending until Mira finishes, then comes back by itself', async () => {
  const app = await loadHook()
  try {
    await app.hook.startConversation()
    const vad = app.detectors[0].options
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array(8000))
    const capture = (await waitForCaptures(app))[0]
    assert.equal(app.state('micHeld'), true)
    assert.equal(app.detectors[0].suppression.at(-1), true)
    // Late detector callbacks while Mira thinks are ignored, not queued.
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array(4000))
    await delay(2300)
    assert.deepEqual(recordingLengths(app), [8000])
    assert.equal(app.state('turnStartedAt'), null)
    assert.equal(app.state('silenceCountdown'), 0)
    completeReply(app, capture.capture_id)
    await delay(700)
    assert.equal(app.states[0].at(-1).incomplete, undefined)
    assert.equal(app.state('micHeld'), false)
    assert.equal(app.state('muted'), false)
    assert.equal(app.state('status'), 'listening')
    assert.equal(app.detectors[0].suppression.at(-1), false)
  } finally { app.cleanup() }
})

test('a mute the learner chose during a reply stays on after Mira finishes', async () => {
  const app = await loadHook()
  try {
    await app.hook.startConversation()
    const vad = app.detectors[0].options
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array(8000))
    const capture = (await waitForCaptures(app))[0]
    app.hook.toggleMute()
    await delay(20)
    completeReply(app, capture.capture_id)
    await delay(700)
    assert.equal(app.state('micHeld'), false)
    assert.equal(app.state('muted'), true)
    assert.equal(app.detectors[0].suppression.at(-1), true)
  } finally { app.cleanup() }
})

test('the speaking timer runs from first speech until the message is sent or cancelled', async () => {
  const app = await loadHook()
  try {
    await app.hook.startConversation()
    const vad = app.detectors[0].options
    assert.equal(app.state('turnStartedAt'), null)
    vad.onSpeechStart()
    vad.onVADMisfire()
    assert.equal(app.state('turnStartedAt'), null)
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array(4000))
    assert.equal(typeof app.state('turnStartedAt'), 'number')
    app.hook.cancelPendingSpeech()
    await delay(10)
    assert.equal(app.state('turnStartedAt'), null)
    vad.onSpeechRealStart()
    const started = app.state('turnStartedAt')
    assert.equal(typeof started, 'number')
    await vad.onSpeechEnd(new Float32Array(8000))
    // A pause and more speech continue the same message and the same timer.
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array(4000))
    assert.equal(app.state('turnStartedAt'), started)
    await waitForCaptures(app)
    assert.equal(app.state('turnStartedAt'), null)
  } finally { app.cleanup() }
})

test('muting during the countdown sends the speech already heard at once', async () => {
  const app = await loadHook()
  try {
    await app.hook.startConversation()
    const vad = app.detectors[0].options
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array(8000))
    assert.equal(app.states[2], 'confirming')
    app.hook.toggleMute()
    await waitForCaptures(app)
    assert.deepEqual(recordingLengths(app), [8000])
    await delay(50)
    assert.equal(app.state('muted'), true)
    assert.equal(app.state('silenceCountdown'), 0)
  } finally { app.cleanup() }
})

test('muting during a paused countdown also sends the held speech', async () => {
  const app = await loadHook()
  try {
    await app.hook.startConversation()
    const vad = app.detectors[0].options
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array(8000))
    app.hook.pausePendingSpeech()
    app.hook.toggleMute()
    await waitForCaptures(app)
    assert.deepEqual(recordingLengths(app), [8000])
  } finally { app.cleanup() }
})

test('ending during model loading disposes a late detector and prevents sending speech', async () => {
  let release
  const app = await loadHook({ detectorGate: new Promise(resolve => { release = resolve }) })
  try {
    const starting = app.hook.startConversation()
    await delay(10)
    assert.equal(app.state('voiceStarting'), true)
    assert.equal(app.detectors.length, 1)
    app.hook.stopConversation()
    assert.ok(app.stoppedTracks > 0)
    release()
    await starting
    assert.equal(app.states[3], false)
    assert.equal(app.state('voiceStarting'), false)
    assert.equal(app.detectors[0].destroyed, true)
    await app.detectors[0].options.onSpeechEnd(new Float32Array(8000))
    assert.equal(app.sent.filter(x => x instanceof ArrayBuffer).length, 0)
  } finally { release(); app.cleanup() }
})

test('stop, reset and disconnect discard buffered speech and ignore late VAD callbacks', async () => {
  await Promise.all(['stop', 'reset', 'disconnect'].map(async action => {
    const app = await loadHook()
    try {
      await app.hook.startConversation()
      const detector = app.detectors[0]
      detector.options.onSpeechStart()
      detector.options.onSpeechRealStart()
      await detector.options.onSpeechEnd(new Float32Array([0.25]))
      detector.options.onSpeechStart()
      detector.options.onSpeechRealStart()
      await detector.options.onSpeechEnd(new Float32Array([0.5]))
      if (action === 'reset') app.hook.reset()
      else if (action === 'stop') app.hook.stopConversation()
      else { app.sockets[0].close(); await delay(0) }
      assert.equal(app.states[3], false)
      assert.equal(detector.destroyed, true)
      assert.ok(app.stoppedTracks > 0)
      await detector.options.onSpeechEnd(new Float32Array(8000))
      await delay(2100)
      assert.equal(app.sent.filter(x => x instanceof ArrayBuffer).length, 0)
    } finally { app.cleanup() }
  }))
})

test('the recording limit includes speech accumulated across pauses', async () => {
  const app = await loadHook()
  try {
    await app.hook.startConversation()
    const vad = app.detectors[0].options
    for (let index = 0; index < 2; index++) {
      vad.onSpeechStart()
      vad.onSpeechRealStart()
      await vad.onSpeechEnd(new Float32Array(900000))
    }
    vad.onSpeechStart()
    vad.onSpeechRealStart()
    vad.onFrameProcessed({}, new Float32Array(120000))
    assert.equal(app.state('recording'), false)
    assert.match(app.state('error'), /within two minutes/)
    assert.equal(app.state('silenceCountdown'), 0)
    assert.equal(app.detectors[0].destroyed, true)
    assert.equal(app.sent.filter(x => x instanceof ArrayBuffer).length, 0)
  } finally { app.cleanup() }
})

test('Silero frame processor rejects short noise and waits through learner pauses', async () => {
  const { FrameProcessor } = await import('@ricky0123/vad-web/dist/frame-processor.js')
  const { Message } = await import('@ricky0123/vad-web/dist/messages.js')
  let probability = 0
  const events = []
  const processor = new FrameProcessor(async () => ({ isSpeech: probability, notSpeech: 1 - probability }), () => {}, {
    positiveSpeechThreshold: 0.5, negativeSpeechThreshold: 0.35,
    redemptionMs: 800, minSpeechMs: 400, preSpeechPadMs: 300, submitUserSpeechOnPause: false,
  }, 32)
  processor.resume()
  const frames = async (count, p) => {
    probability = p
    for (let i = 0; i < count; i++) await processor.process(new Float32Array(512), event => events.push(event))
  }
  await frames(3, 0.8)
  await frames(38, 0.05)
  assert.ok(events.some(event => event.msg === Message.VADMisfire))
  assert.equal(events.filter(event => event.msg === Message.SpeechRealStart).length, 0)
  assert.equal(events.filter(event => event.msg === Message.SpeechEnd).length, 0)
  await frames(15, 0.8)
  assert.equal(events.filter(event => event.msg === Message.SpeechRealStart).length, 1)
  await frames(20, 0.05) // 640 ms pause: the learner can continue.
  assert.equal(events.filter(event => event.msg === Message.SpeechEnd).length, 0)
  await frames(8, 0.8)
  await frames(38, 0.05)
  const ended = events.filter(event => event.msg === Message.SpeechEnd)
  assert.equal(ended.length, 1)
  assert.ok(ended[0].audio.length > (15 + 8) * 512)
})

test('detector uses local assets and releases ONNX resources if audio startup fails', async () => {
  for (const failure of [false, true]) {
    let options, instance, finishInference, released = 0, stopped = 0
    const lifecycle = []
    const inference = new Promise(resolve => { finishInference = resolve })
    const context = vm.createContext({ performance })
    const dependency = new vm.SyntheticModule(['MicVAD'], function () {
      this.setExport('MicVAD', { new: async value => {
        options = value
        instance = {
          processFrame: async () => { lifecycle.push('frame'); await inference },
          start: async () => { lifecycle.push('start'); if (failure) throw new Error('worklet failed') },
          pause: async () => { lifecycle.push('pause') },
          destroy: async () => { if (failure) throw new Error('audio nodes not initialized'); released++ },
          model: { release: async () => { released++ } },
        }
        return instance
      } })
    }, { context })
    const module = new vm.SourceTextModule(await readFile(new URL('../src/features/voice/voiceDetector.js', import.meta.url), 'utf8'), {
      context, initializeImportMeta: meta => { meta.env = { BASE_URL: '/practice/' } },
      importModuleDynamically: async () => { await dependency.link(() => {}); await dependency.evaluate(); return dependency },
    })
    await module.link(() => {})
    await module.evaluate()
    const promise = module.namespace.createVoiceDetector({ stream: { getTracks: () => [{ stop: () => { stopped++ } }] }, audioContext: {} })
    if (failure) {
      await assert.rejects(promise, /worklet failed/)
      assert.ok(stopped > 0)
    } else {
      const detector = await promise
      const frame = instance.processFrame(new Float32Array(512))
      await instance.processFrame(new Float32Array(512))
      const pausing = detector.setSuppressed(true)
      await delay(0)
      assert.deepEqual(lifecycle, ['start', 'frame'])
      finishInference()
      await frame
      await pausing
      assert.deepEqual(lifecycle, ['start', 'frame', 'pause'])
      await options.pauseStream()
      assert.equal(stopped, 0)
      assert.equal(await options.resumeStream(), await options.getStream())
      await detector.setSuppressed(false)
      assert.deepEqual(lifecycle, ['start', 'frame', 'pause', 'start'])
      await detector.destroy()
      await detector.destroy()
    }
    assert.equal(released, 1)
    assert.equal(options.startOnLoad, false)
    assert.equal(options.baseAssetPath, '/practice/vad/')
    assert.equal(options.onnxWASMBasePath, '/practice/vad/')
    assert.equal(options.model, 'v5')
    const ort = { env: { wasm: {} } }
    options.ortConfig(ort)
    assert.equal(ort.env.wasm.numThreads, 1)
  }
})

test('replay has the same echo protection on completion, manual stop, and autoplay failure', async () => {
  for (const outcome of ['ended', 'stopped', 'failed']) {
    const app = await loadHook({ replayError: outcome === 'failed' ? 'Playback blocked' : '' })
    try {
      await app.hook.startConversation()
      const vad = app.detectors[0].options
      const item = { id, audio: ['blob:reply'] }
      app.hook.replay(item)
      await delay(0)
      const before = app.sent.length
      vad.onSpeechRealStart()
      await vad.onSpeechEnd(new Float32Array(8000))
      assert.equal(app.sent.length, before)
      if (outcome === 'ended') app.audios[0].onended()
      if (outcome === 'stopped') app.hook.replay(item)
      assert.equal(app.states[2], 'resuming')
      await delay(550)
      assert.equal(app.states[2], 'listening')
      assert.deepEqual(app.detectors[0].suppression, [true, false])
      vad.onSpeechRealStart()
      await vad.onSpeechEnd(new Float32Array(8000))
      await waitForCaptures(app)
      assert.equal(app.sent.filter(x => x instanceof ArrayBuffer).length, 1)
      if (outcome === 'failed') assert.equal(app.notices.length, 1)
    } finally { app.cleanup() }
  }
})

test('a new replay cancels the old resume timer and reset cannot restart detection', async () => {
  const app = await loadHook()
  try {
    await app.hook.startConversation()
    const vad = app.detectors[0].options
    app.hook.replay({ id: 'first', audio: ['blob:1'] })
    await delay(0)
    app.audios[0].onended()
    app.hook.replay({ id: 'second', audio: ['blob:2'] })
    await delay(550)
    vad.onSpeechRealStart()
    await vad.onSpeechEnd(new Float32Array(8000))
    assert.equal(app.sent.filter(x => x instanceof ArrayBuffer).length, 0)
    assert.deepEqual(app.detectors[0].suppression, [true, true])
    app.audios[1].onended()
    app.hook.reset()
    await delay(550)
    assert.equal(app.states[3], false)
    assert.equal(app.detectors[0].destroyed, true)
    assert.deepEqual(app.detectors[0].suppression, [true, true])
  } finally { app.cleanup() }
})

test('hook counts confirmed initial speech, saves on cancel/mute/stop, and preserves fractional practice', async () => {
  const cache = new Map()
  const app = await loadHook({ activeTimeEnabled: true, savedDuration: 60,
    storage: { getItem: key => cache.get(key), setItem: (key, value) => cache.set(key, value) } })
  try {
    await app.hook.startConversation()
    const vad = app.detectors[0].options
    for (let index = 0; index < 1250; index++) {
      vad.onFrameProcessed({ isSpeech: 0.9 }, new Float32Array(512), { start: index * 32, end: (index + 1) * 32 })
      if (index === 0) vad.onSpeechStart()
      if (index === 11) vad.onSpeechRealStart()
    }
    for (let i = 0; i < 25; i++) vad.onFrameProcessed({ isSpeech: 0 }, new Float32Array(512), { start: 40000 + i * 32, end: 40032 + i * 32 })
    await vad.onSpeechEnd(new Float32Array(512))
    app.hook.cancelPendingSpeech()
    assert.equal(app.state('activeSeconds'), 100)
    await delay(0)
    const checkpoints = app.sent.filter(x => typeof x === 'string').map(JSON.parse).filter(x => x.type === 'session.duration.update')
    assert.equal(checkpoints.at(-1).duration_seconds, 100)
    assert.equal(checkpoints.at(-1).database_session_id, id)
    vad.onFrameProcessed({ isSpeech: 0.9 }, new Float32Array(512), { start: 50000, end: 50032 })
    vad.onVADMisfire()
    app.hook.toggleMute()
    await delay(0)
    app.hook.stopConversation()
    assert.equal(app.state('activeSeconds'), 100)
    const record = JSON.parse(cache.values().next().value)
    assert.equal(record.total, 100)
    assert.equal(record.saved, 100)
    assert.equal(app.sent.some(x => typeof x === 'string' && JSON.parse(x).type === 'session.stop'), false)
  } finally { app.cleanup() }
})

test('replay still counts while microphone muted and failed autoplay adds no practice', async () => {
  for (const replayError of [undefined, 'blocked']) {
    const app = await loadHook({ activeTimeEnabled: true, replayError })
    try {
      await app.hook.startConversation()
      await app.hook.replay({ id: 'replay', audio: ['blob:1'] })
      app.hook.toggleMute()
      await delay(1100)
      app.hook.stopConversation()
      assert.equal(app.state('activeSeconds'), replayError ? 0 : 1)
      if (!replayError) assert.equal(app.state('durationWarning'), '')
    } finally { app.cleanup() }
  }
})

test('reset receives final acknowledgement before new baseline; failed finalization preserves history', async () => {
  for (const resetError of [false, true]) {
    const app = await loadHook({ activeTimeEnabled: true, savedDuration: 12, resetError,
      history: [{ role: 'user', text: 'Earlier practice' }] })
    try {
      await app.hook.startConversation()
      assert.equal(await app.hook.reset(), !resetError)
      const reset = app.sent.filter(x => typeof x === 'string').map(JSON.parse).find(x => x.type === 'session.reset')
      assert.equal(reset.duration_seconds, 12)
      assert.equal(reset.database_session_id, id)
      assert.equal(app.state('activeSeconds'), resetError ? 12 : 0)
      assert.equal(app.state('messages').length, resetError ? 1 : 0)
      assert.equal(app.sockets[0].readyState, 1)
    } finally { app.cleanup() }
  }
})

test('an unacknowledged reset preserves fractional local recovery and closes after a bounded wait', async () => {
  const cache = new Map()
  const app = await loadHook({ activeTimeEnabled: true, savedDuration: 60, resetAck: false, resetWaitMs: 50,
    storage: { getItem: key => cache.get(key), setItem: (key, value) => cache.set(key, value) } })
  try {
    await app.hook.startConversation()
    const vad = app.detectors[0].options
    for (let i = 0; i < 16; i++) vad.onFrameProcessed({ isSpeech: 0.9 }, new Float32Array(512), { start: i * 32, end: (i + 1) * 32 })
    vad.onSpeechRealStart()
    assert.equal(await app.hook.reset(), false)
    const record = JSON.parse(cache.values().next().value)
    assert.equal(record.total, 60.512)
    assert.equal(record.saved, 60)
    assert.equal(app.sockets[0].readyState, 3)
    assert.match(app.state('durationWarning'), /not confirmed/)
    assert.equal(app.detectors[0].destroyed, true)
  } finally { app.cleanup() }
})

test('duration database errors leave replay and microphone behavior intact', async () => {
  const app = await loadHook({ activeTimeEnabled: true })
  try {
    await app.hook.startConversation()
    await app.hook.replay({ id: 'replay', audio: ['blob:1'] })
    app.sockets[0].receive({ type: 'session.duration.error', session_id: 'session', database_session_id: id,
      code: 'database', message: 'Practice time could not be saved.' })
    assert.equal(app.state('recording'), true)
    assert.equal(app.state('playingId'), 'replay')
    assert.equal(app.audios[0].paused, undefined)
    assert.equal(app.state('error'), '')
    assert.match(app.state('durationWarning'), /could not be saved/)
  } finally { app.cleanup() }
})

test('visual cards stream in order, stay hidden with the reply, and survive the final snapshot', async () => {
  const app = await loadHook()
  try {
    await app.hook.sendText('Yesterday I go to work.')
    const handshake = app.sent.map(value => typeof value === 'string' ? JSON.parse(value) : null).find(value => value?.type === 'session.start')
    assert.deepEqual(handshake.capabilities, { ui_cards: true })
    const card = { type: 'correction', data: { items: [{ original: 'Yesterday I go to work.', corrected: 'Yesterday I went to work.', reason: 'Use the past tense.' }] } }
    const ws = app.sockets[0]
    ws.receive({ type: 'turn.started', turn_id: id })
    ws.receive({ type: 'assistant.text.delta', turn_id: id, seq: 0, part_index: 0, text: 'Use the past tense. ' })
    ws.receive({ type: 'assistant.ui', turn_id: id, part_index: 1, ui: card })
    ws.receive({ type: 'assistant.ui', turn_id: id, part_index: 1, ui: card })
    ws.receive({ type: 'assistant.ui', turn_id: id, part_index: 2, ui: { type: 'quiz', data: {} } })
    ws.receive({ type: 'assistant.text.delta', turn_id: id, seq: 1, part_index: 2, text: 'Try again?' })
    ws.receive({ type: 'assistant.text.delta', turn_id: id, seq: 1, part_index: 2, text: 'Try again?' })
    // Nothing is shown before the spoken reply starts.
    assert.equal(app.states[0].at(-1).text, '')
    assert.equal(app.states[0].at(-1).parts, undefined)
    ws.receive({ type: 'audio.start', turn_id: id, sample_rate: 24000 })
    ws.receive(replyFrame(new ArrayBuffer(480)))
    const final = [{ type: 'text', data: { text: 'Use the past tense.' } }, card, { type: 'text', data: { text: 'Try again?' } }]
    ws.receive({ type: 'assistant.text.done', turn_id: id, text: 'Use the past tense.\n\nTry again?', parts: final })
    ws.receive({ type: 'audio.end', turn_id: id })
    ws.receive({ type: 'turn.completed', turn_id: id })
    await delay(70)
    const message = app.states[0].at(-1)
    // The hook runs in another VM realm, so nested arrays are compared by value.
    assert.deepEqual(JSON.parse(JSON.stringify(message.parts)), final)
    assert.equal(message.text, 'Use the past tense.\n\nTry again?')
    assert.equal(message.audio.length, 1)
    // A late card for a finished turn cannot change it.
    ws.receive({ type: 'assistant.ui', turn_id: id, part_index: 3, ui: { type: 'practice', data: { instruction: 'Late.' } } })
    assert.deepEqual(JSON.parse(JSON.stringify(app.states[0].at(-1).parts)), final)
  } finally { app.cleanup() }
})

test('interrupted replies keep completed cards; cancelled turns ignore later cards', async () => {
  const app = await loadHook()
  try {
    await app.hook.sendText('Hello')
    const card = { type: 'vocabulary', data: { expression: 'figure out', meaning: 'Find a solution.', example: 'I figured it out.' } }
    const ws = app.sockets[0]
    ws.receive({ type: 'turn.started', turn_id: id })
    ws.receive({ type: 'assistant.text.delta', turn_id: id, seq: 0, part_index: 0, text: 'Here is a phrase.' })
    ws.receive({ type: 'assistant.ui', turn_id: id, part_index: 1, ui: card })
    ws.receive({ type: 'turn.cancelled', turn_id: id })
    ws.receive({ type: 'assistant.ui', turn_id: id, part_index: 2, ui: { type: 'practice', data: { instruction: 'Too late.' } } })
    const message = app.states[0].at(-1)
    assert.equal(message.incomplete, true)
    assert.deepEqual(message.parts, [{ type: 'text', data: { text: 'Here is a phrase.' } }, card])
  } finally { app.cleanup() }
})

test('restored history renders stored cards and falls back to text for incompatible parts', async () => {
  const card = { type: 'practice', data: { instruction: 'Say it again.' } }
  const app = await loadHook({ databaseSessionId: id, history: [
    { role: 'user', text: 'I go yesterday.' },
    { role: 'assistant', text: 'Use went.', parts: [{ type: 'text', data: { text: 'Use went.' } }, card] },
    { role: 'assistant', text: 'Old reply.', parts: [{ type: 'quiz', data: {} }] },
  ] })
  try {
    await app.hook.sendText('Next')
    const [user, withCard, fallback] = app.states[0]
    assert.equal(user.parts, undefined)
    assert.deepEqual(withCard.parts, [{ type: 'text', data: { text: 'Use went.' } }, card])
    assert.equal(fallback.text, 'Old reply.')
    assert.equal(fallback.parts, undefined)
  } finally { app.cleanup() }
})

test('streamed cards are revealed with the reply when playback starts', async () => {
  const app = await loadHook({ replayError: 'blocked' })
  try {
    await app.hook.sendText('Hello')
    const card = { type: 'practice', data: { instruction: 'Say it again.' } }
    const ws = app.sockets[0]
    ws.receive({ type: 'turn.started', turn_id: id })
    ws.receive({ type: 'assistant.text.delta', turn_id: id, seq: 0, part_index: 0, text: 'Nice. ' })
    ws.receive({ type: 'assistant.ui', turn_id: id, part_index: 1, ui: card })
    ws.receive({ type: 'assistant.text.done', turn_id: id, text: 'Nice.' })
    ws.receive({ type: 'turn.completed', turn_id: id })
    await delay(20)
    // Text-only snapshots (no parts) never remove a card that already arrived.
    assert.deepEqual(app.states[0].at(-1).parts, [{ type: 'text', data: { text: 'Nice. ' } }, card])
  } finally { app.cleanup() }
})

test('live vocabulary suggestions replace the panel list and ignore malformed events', async () => {
  const app = await loadHook()
  try {
    assert.equal(await app.hook.sendText('Hello'), true)
    assert.equal(app.state('vocabulary'), null)
    const ws = app.sockets[0]
    const item = { id: 'w', term: 'layover', item_type: 'word', part_of_speech: 'noun', definition: 'a short stop', example: 'We had a layover.', used: false }
    ws.receive({ type: 'vocabulary.suggestions', protocol_version: 1, session_id: 'session', scenario: 'A delayed flight', items: [item] })
    // The hook runs in its own VM context, so compare plain data.
    assert.deepEqual(JSON.parse(JSON.stringify(app.state('vocabulary'))), { scenario: 'A delayed flight', items: [item] })
    ws.receive({ type: 'vocabulary.suggestions', protocol_version: 1, session_id: 'session', items: [{ term: 'broken' }] })
    assert.equal(app.state('vocabulary').items[0].term, 'layover')
    ws.receive({ type: 'vocabulary.suggestions', protocol_version: 1, session_id: 'session', scenario: 'A delayed flight', items: [{ ...item, used: true }] })
    assert.equal(app.state('vocabulary').items[0].used, true)
  } finally { app.cleanup() }
})
