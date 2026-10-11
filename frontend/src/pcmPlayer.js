// Schedule PCM buffers on one Web Audio clock. BufferSource handles resampling
// from provider rate to the device rate; there is no WAV decoder per frame.
export class PcmPlayer {
  constructor(context, { onBeforeStart = () => {}, onStarted, onEnded, onUnderrun = () => {} }) {
    this.context = context
    this.onStarted = onStarted
    this.onBeforeStart = onBeforeStart
    this.onEnded = onEnded
    this.onUnderrun = onUnderrun
    this.sources = new Set()
    this.pending = []
    this.pendingSeconds = 0
    this.nextTime = 0
    this.started = false
    this.finished = false
    this.cancelled = false
    this.timer = null
  }

  append(pcm, sampleRate) {
    if (this.cancelled) return
    if (this.context.state !== 'running') throw new Error('Audio playback is paused. Tap “Play reply” to listen.')
    const view = new DataView(pcm)
    const buffer = this.context.createBuffer(1, pcm.byteLength / 2, sampleRate)
    const samples = buffer.getChannelData(0)
    for (let i = 0; i < samples.length; i++) samples[i] = view.getInt16(i * 2, true) / 32768
    this.pending.push(buffer)
    this.pendingSeconds += buffer.duration
    if (this.started || this.pendingSeconds >= 0.12) this.schedule()
  }

  schedule() {
    while (this.pending.length) {
      const buffer = this.pending.shift()
      this.pendingSeconds -= buffer.duration
      const now = this.context.currentTime
      if (this.started && this.nextTime < now) this.onUnderrun()
      const when = Math.max(this.nextTime, now + 0.02)
      if (!this.started) {
        // Suppress microphone input before the first source can become audible.
        this.onBeforeStart()
        this.started = true
        this.timer = setTimeout(() => { if (!this.cancelled) this.onStarted() }, Math.max(0, (when - now) * 1000))
      }
      const source = this.context.createBufferSource()
      source.buffer = buffer
      source.connect(this.context.destination)
      this.sources.add(source)
      source.onended = () => {
        source.disconnect()
        this.sources.delete(source)
        this.complete()
      }
      source.start(when)
      this.nextTime = when + buffer.duration
    }
  }

  end() {
    if (this.cancelled) return
    this.finished = true
    this.schedule()
    this.complete()
  }

  complete() {
    if (this.finished && !this.sources.size && !this.pending.length && !this.cancelled) {
      this.cancelled = true
      this.onEnded()
    }
  }

  stop() {
    this.cancelled = true
    clearTimeout(this.timer)
    for (const source of this.sources) {
      source.onended = null
      source.stop()
      source.disconnect()
    }
    this.sources.clear()
    this.pending = []
  }
}
