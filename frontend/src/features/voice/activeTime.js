const MAX_SECONDS = 2_147_483_647
const RECOVERY_PREFIX = 'voice.active-time.v1:'

// One monotonic timeline shared by speech and playback. Union intervals before
// flooring the cumulative total, so small segments and overlaps stay accurate.
export class ActiveTime {
  constructor(seconds = 0) {
    this.baseline = seconds
    this.intervals = []
    this.milliseconds = 0
  }

  add(start, end) {
    if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start) return
    let low = 0, high = this.intervals.length
    while (low < high) {
      const middle = (low + high) >>> 1
      if (this.intervals[middle][1] < start) low = middle + 1
      else high = middle
    }
    let index = low
    while (index < this.intervals.length && this.intervals[index][0] <= end) {
      const [a, b] = this.intervals[index++]
      start = Math.min(start, a)
      end = Math.max(end, b)
      this.milliseconds -= b - a
    }
    this.intervals.splice(low, index - low, [start, end])
    this.milliseconds += end - start
  }

  get seconds() {
    return Math.min(MAX_SECONDS, this.baseline + this.milliseconds / 1000)
  }

  advance(saved) {
    // Advance the whole-second baseline without discarding our fractional tail.
    this.baseline += Math.max(0, saved - Math.floor(this.seconds))
  }
}

export function formatActiveTime(seconds) {
  const whole = Math.floor(seconds)
  const minutes = Math.floor(whole / 60)
  return `${minutes}:${String(whole % 60).padStart(2, '0')}`
}

// Measurement and retry state live outside React renders. Only one cumulative
// checkpoint is in flight; every retry reads the newest total.
export class ActiveTimeSync {
  constructor({ send, storage, onChange = () => {}, onWarning = () => {}, onWriterLost = () => {},
    sample = () => {}, setTimer = (callback, delay) => setTimeout(callback, delay),
    clearTimer = timer => clearTimeout(timer) }) {
    Object.assign(this, { send, storage, onChange, onWarning, onWriterLost, sample, setTimer, clearTimer })
    this.clock = new ActiveTime()
    this.saved = 0
    this.enabled = false
    this.inFlight = null
    this.retryTimer = null
    this.backoff = 5000
    this.waiters = new Set()
  }

  ready(payload) {
    this.detach()
    this.id = payload.database_session_id
    this.socketId = payload.session_id
    this.enabled = payload.capabilities?.active_time === true
    const saved = Number.isInteger(payload.duration_seconds) ? payload.duration_seconds : 0
    let cached
    try { cached = JSON.parse(this.storage?.getItem(RECOVERY_PREFIX + this.id) ?? 'null') } catch { /* memory fallback */ }
    const valid = cached && Number.isFinite(cached.total) && cached.total >= 0 && cached.total <= MAX_SECONDS &&
      Number.isInteger(cached.saved) && cached.saved >= 0 && cached.saved <= cached.total
    // Memory survives socket reconnects even when storage is unavailable.
    const memory = this.previousId === this.id ? this.clock.seconds : 0
    this.clock = new ActiveTime(Math.max(saved, valid ? cached.total : 0, memory))
    this.saved = saved
    this.previousId = this.id
    this.recoveryTarget = Math.floor(this.clock.seconds)
    this.onWarning('')
    this.persist()
    this.checkpoint()
  }

  add(start, end) {
    if (!this.enabled) return
    this.clock.add(start, end)
    this.onChange(Math.floor(this.clock.seconds))
  }

  persist() {
    try { this.storage?.setItem(RECOVERY_PREFIX + this.id, JSON.stringify({ total: this.clock.seconds, saved: this.saved })) } catch { /* storage is optional */ }
    this.onChange(Math.floor(this.clock.seconds))
  }

  checkpoint() {
    this.sample()
    if (!this.id) return
    this.persist()
    if (!this.enabled || this.inFlight || this.retryTimer || Math.floor(this.clock.seconds) <= this.saved) return
    this.inFlight = Math.floor(this.clock.seconds)
    this.send('session.duration.update', { database_session_id: this.id, duration_seconds: this.inFlight })
    this.retryTimer = this.setTimer(() => {
      this.retryTimer = null
      this.inFlight = null
      this.onWarning('Practice time is waiting to save. Retrying…')
      this.backoff = Math.min(30000, this.backoff * 2)
      this.checkpoint()
    }, this.backoff)
  }

  matches(payload) {
    return this.enabled && payload.session_id === this.socketId && payload.database_session_id === this.id
  }

  acknowledge(payload) {
    if (!this.matches(payload) || !Number.isInteger(payload.duration_seconds) || payload.duration_seconds < 0 || payload.duration_seconds > MAX_SECONDS) return
    this.saved = Math.max(this.saved, payload.duration_seconds)
    this.clock.advance(this.saved)
    this.persist()
    // A delayed acknowledgement for an earlier attempt cannot release a newer one.
    if (this.inFlight !== null && payload.duration_seconds < this.inFlight) return
    this.clearTimer(this.retryTimer)
    this.retryTimer = null
    this.inFlight = null
    this.backoff = 5000
    this.onWarning('')
    for (const waiter of this.waiters) waiter()
    this.checkpoint()
  }

  error(payload) {
    if (!this.matches(payload)) return
    this.onWarning(payload.message || 'Practice time could not be saved. Retrying…')
    if (payload.code === 'writer_lost') {
      this.detach()
      this.onWriterLost()
    } else if (payload.code === 'session_inactive') {
      this.detach()
    }
    // Database errors keep the timeout and latest total for bounded retries.
  }

  waitForSaved(timeout = 5000) {
    this.checkpoint()
    return this.waitFor(Math.floor(this.clock.seconds), timeout)
  }

  waitForRecovery(timeout = 5000) {
    return this.waitFor(this.recoveryTarget ?? 0, timeout)
  }

  waitFor(target, timeout) {
    if (!this.enabled || target <= this.saved) return Promise.resolve(true)
    return new Promise(resolve => {
      const done = () => {
        if (target > this.saved && this.enabled) return
        this.clearTimer(timer)
        this.waiters.delete(done)
        resolve(this.enabled)
      }
      const timer = this.setTimer(() => { this.waiters.delete(done); resolve(false) }, timeout)
      this.waiters.add(done)
    })
  }

  detach() {
    if (this.id) this.persist()
    this.enabled = false
    this.clearTimer(this.retryTimer)
    this.retryTimer = null
    this.inFlight = null
    for (const waiter of this.waiters) waiter()
  }
}

// Positive VAD frames remain tentative until the detector confirms the segment.
// Pre-padding, negative frames and redemption silence never enter this timeline.
export class ConfirmedSpeechTime {
  constructor(onInterval, now = () => performance.now()) {
    this.onInterval = onInterval
    this.now = now
    this.reset()
  }

  frame(probabilities, samples, timing) {
    if (probabilities.isSpeech < 0.5) return
    const end = timing?.end ?? this.now()
    const start = timing?.start ?? end - samples.length / 16000 * 1000
    if (this.confirmed) this.onInterval(start, end)
    else this.pending.push([start, end])
  }

  confirm() {
    if (this.confirmed) return
    this.confirmed = true
    for (const [start, end] of this.pending) this.onInterval(start, end)
    this.pending = []
  }

  reset() { this.pending = []; this.confirmed = false }
}

// HTML media events mark audible intervals. Seeks close an interval and wait for
// playing again; currentTime jumps never add practice time.
export class MediaPlaybackTime {
  constructor(audio, onInterval, onBoundary, now = () => performance.now()) {
    Object.assign(this, { audio, onInterval, onBoundary, now })
    this.start = null
    this.listeners = {
      playing: () => { if (this.start === null) this.start = this.now() },
      waiting: () => this.close(), pause: () => this.close(),
      seeking: () => this.close(), ended: () => this.close(), error: () => this.close(),
    }
    for (const [name, listener] of Object.entries(this.listeners)) audio.addEventListener(name, listener)
  }

  sample() {
    if (this.start === null) return
    const end = this.now()
    this.onInterval(this.start, end)
    this.start = end
  }

  close() {
    this.sample()
    this.start = null
    this.onBoundary()
  }

  dispose() {
    this.close()
    for (const [name, listener] of Object.entries(this.listeners)) this.audio.removeEventListener(name, listener)
  }
}
