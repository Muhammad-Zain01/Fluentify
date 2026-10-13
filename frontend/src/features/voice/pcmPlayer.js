// Schedule PCM buffers on one Web Audio clock. BufferSource handles resampling
// from provider rate to the device rate; there is no WAV decoder per frame.
export class PcmPlayer {
  constructor(context, { onBeforeStart = () => {}, onStarted, onEnded, onUnderrun = () => {}, onInterval = () => {}, onBoundary = () => {}, now = () => performance.now() }) {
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
    this.onInterval = onInterval
    this.onBoundary = onBoundary
    this.now = now
    this.spans = []
    this.lastAudioTime = context.currentTime
    this.anchorAudioTime = context.currentTime
    this.anchorWallTime = this.now()
    this.audibleStarted = false
    this.sample = this.sample.bind(this)
    this.stateChanged = () => {
      this.sample()
      // Start a new mapping after suspension; a fixed running-clock anchor
      // avoids counting timer jitter as gaps/overlaps between rendered spans.
      this.anchorAudioTime = this.context.currentTime
      this.anchorWallTime = this.now()
    }
    this.context.addEventListener?.('statechange', this.stateChanged)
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
    this.sample()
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
        this.timer = setInterval(this.sample, 20)
      }
      const source = this.context.createBufferSource()
      source.buffer = buffer
      source.connect(this.context.destination)
      this.sources.add(source)
      source.onended = () => {
        this.sample()
        source.disconnect()
        this.sources.delete(source)
        this.complete()
      }
      source.start(when)
      this.nextTime = when + buffer.duration
      this.spans.push([when, this.nextTime])
    }
  }

  sample() {
    if (this.cancelled) return
    const end = this.context.currentTime
    let rendered = false
    for (const [a, b] of this.spans) {
      const start = Math.max(a, this.lastAudioTime)
      const stop = Math.min(b, end)
      if (stop > start) {
        if (!this.audibleStarted) { this.audibleStarted = true; this.onStarted() }
        this.onInterval(this.anchorWallTime + (start - this.anchorAudioTime) * 1000,
          this.anchorWallTime + (stop - this.anchorAudioTime) * 1000)
        rendered = true
      }
    }
    this.lastAudioTime = end
    this.spans = this.spans.filter(([, b]) => b > end)
    if (rendered && !this.spans.length) this.onBoundary()
  }

  disposeTiming() {
    clearInterval(this.timer)
    this.context.removeEventListener?.('statechange', this.stateChanged)
    this.spans = []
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
      this.disposeTiming()
      this.onEnded()
    }
  }

  stop() {
    this.sample()
    this.cancelled = true
    this.disposeTiming()
    for (const source of this.sources) {
      source.onended = null
      source.stop()
      source.disconnect()
    }
    this.sources.clear()
    this.pending = []
    this.onBoundary()
  }
}
