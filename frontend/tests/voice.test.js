import assert from 'node:assert/strict'
import { test } from 'node:test'
import { readFile } from 'node:fs/promises'
import vm from 'node:vm'
import { PROTOCOL_VERSION, HEADER_SIZE, decodeReply, encodeRecording, pcmWav } from '../src/voiceProtocol.js'
import { PcmPlayer } from '../src/pcmPlayer.js'

const id = '12345678-1234-1234-1234-123456789abc'
const delay = ms => new Promise(resolve => setTimeout(resolve, ms))

function replyFrame(pcm) {
  const frame = encodeRecording(id, pcm)
  new DataView(frame).setUint8(1, 3)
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

async function loadHook({ microphoneError } = {}) {
  const states = []
  const refs = []
  let effects = []
  const sent = []
  const sockets = []
  class WebSocket {
    static OPEN = 1
    constructor() { this.readyState = 1; sockets.push(this); queueMicrotask(() => this.onopen?.()) }
    send(data) {
      sent.push(data)
      if (typeof data === 'string' && JSON.parse(data).type === 'session.start') {
        queueMicrotask(() => this.receive({ type: 'session.ready', protocol_version: 1, session_id: 'session', resume_token: 'resume',
          output: { sample_rate: 24000 }, capabilities: { batch_stt: true } }))
      }
    }
    receive(payload) { this.onmessage?.({ data: payload instanceof ArrayBuffer ? payload : JSON.stringify(payload) }) }
    close() { this.readyState = 3; queueMicrotask(() => this.onclose?.()) }
  }
  const context = vm.createContext({ window: { AudioContext, MediaRecorder: function () {} }, WebSocket,
    navigator: { mediaDevices: { getUserMedia: async () => { throw microphoneError || new Error('unexpected microphone call') } } },
    URL, Blob, crypto, performance, console, setTimeout, clearTimeout, setInterval, clearInterval, ArrayBuffer, DataView })
  const react = new vm.SyntheticModule(['useState', 'useRef', 'useEffect'], function () {
    this.setExport('useState', initial => { const index = states.length; states.push(initial); return [initial, value => { states[index] = typeof value === 'function' ? value(states[index]) : value }] })
    this.setExport('useRef', initial => { const ref = { current: initial }; refs.push(ref); return ref })
    this.setExport('useEffect', fn => { effects.push(fn()) })
  }, { context })
  const protocol = new vm.SyntheticModule(['PROTOCOL_VERSION', 'decodeReply', 'encodeRecording', 'pcmWav'], function () {
    for (const [name, value] of Object.entries({ PROTOCOL_VERSION, decodeReply, encodeRecording, pcmWav })) this.setExport(name, value)
  }, { context })
  const player = new vm.SyntheticModule(['PcmPlayer'], function () { this.setExport('PcmPlayer', PcmPlayer) }, { context })
  const module = new vm.SourceTextModule(await readFile(new URL('../src/useVoiceChat.js', import.meta.url), 'utf8'), {
    context, initializeImportMeta: meta => { meta.env = {} },
  })
  await module.link(specifier => specifier === 'react' ? react : specifier.includes('pcmPlayer') ? player : protocol)
  await module.evaluate()
  const notices = []
  const notify = Object.fromEntries(['info', 'warning'].map(key => [key, message => notices.push(message)]))
  const hook = module.namespace.default(notify)
  return { hook, states, sockets, sent, notices, cleanup: () => effects.forEach(fn => fn?.()) }
}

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

test('microphone permission denial remains distinct from connection failure', async () => {
  const denied = new Error('Permission denied')
  denied.name = 'NotAllowedError'
  const app = await loadHook({ microphoneError: denied })
  try {
    await app.hook.startRecording()
    assert.match(app.states[5], /Allow microphone access/)
    assert.equal(app.states[1], 'connected')
  } finally { app.cleanup() }
})
