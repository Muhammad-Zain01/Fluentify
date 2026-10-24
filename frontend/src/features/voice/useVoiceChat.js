import { useEffect, useRef, useState } from 'react'
import { PcmPlayer } from './pcmPlayer'
import { MIC_GAIN, createMicGain } from './micGain'
import { createVoiceDetector } from './voiceDetector'
import { PROTOCOL_VERSION, decodeReply, encodeRecording, pcmWav, speechWav } from './voiceProtocol'
import { API_URL } from '../../lib/apiClient'
import { ActiveTimeSync, ConfirmedSpeechTime, MediaPlaybackTime } from './activeTime'
import { addCardPart, addTextPart, hasCards, validateParts } from './replyParts'
import { parseSuggestions } from '../vocabulary/suggestions'

const WS_URL = `${API_URL.replace(/^http/, 'ws')}/api/voice/ws`
const ECHO_TAIL_MS = 500
// Time to think before a finished turn is sent; Send (or the S key) skips it.
const SILENCE_CONFIRMATION_MS = 5000
const MAX_SPEECH_SAMPLES = 16000 * 120

// `audio` holds the learner's session audio choices: { microphone, speechSpeed, micGain }.
export default function useVoiceChat(notify, databaseSessionId, audio = {}) {
  const [messages, setMessages] = useState([])
  const [connection, setConnection] = useState('disconnected')
  const [status, setStatus] = useState('ready')
  const [recording, setRecording] = useState(false)
  const [error, setError] = useState('')
  const [sessionPerformance, setSessionPerformance] = useState(null)
  // The title the server wrote for this conversation while it was open.
  const [generatedTitle, setGeneratedTitle] = useState(null)
  // Words picked for the learner's next reply; null until the server suggests some.
  const [vocabulary, setVocabulary] = useState(null)
  const [vocabularyRegenerating, setVocabularyRegenerating] = useState(false)
  const [vocabularyNotice, setVocabularyNotice] = useState(null)
  const vocabularyPendingRef = useRef(false)
  const [playingId, setPlayingId] = useState(null)
  const socketRef = useRef(null)
  const audioSettingsRef = useRef(audio)
  const connectingRef = useRef(null)
  const sessionRef = useRef(null)
  const resumeRef = useRef(null)
  const detectorRef = useRef(null)
  const streamRef = useRef(null)
  const micGainRef = useRef(null)
  const contextRef = useRef(null)
  const playerRef = useRef(null)
  const audioRef = useRef(null)
  const activeRef = useRef(null)
  const urlsRef = useRef([])
  const busyRef = useRef(false)
  const generationRef = useRef(0)
  const heartbeatRef = useRef(null)
  const voiceTokenRef = useRef(0)
  const voiceActiveRef = useRef(false)
  const userSpeakingRef = useRef(false)
  const inputRef = useRef(null)
  const outputActiveRef = useRef(false)
  const echoBlockedRef = useRef(false)
  const echoTimerRef = useRef(null)
  const echoEpochRef = useRef(0)
  const silenceTimerRef = useRef(null)
  const silenceTickerRef = useRef(null)
  const pendingSpeechRef = useRef(null)
  // Speech finished while a previous reply was still being prepared; sent once that reply ends.
  const deferredSpeechRef = useRef(null)
  const submittingSpeechRef = useRef(false)
  const mutedRef = useRef(false)
  const [voiceStarting, setVoiceStarting] = useState(false)
  const [silenceCountdown, setSilenceCountdown] = useState(0)
  const [silencePaused, setSilencePaused] = useState(false)
  const silencePausedRef = useRef(false)
  const [muted, setMuted] = useState(false)
  // When the learner began the message now being spoken; null between messages.
  const [turnStartedAt, setTurnStartedAt] = useState(null)
  // From sending a message until Mira's reply ends, the microphone ignores input.
  // Separate from the learner's own mute, which it never changes.
  const replyHoldRef = useRef(false)
  const [micHeld, setMicHeld] = useState(false)
  const [performanceCadence, setPerformanceCadence] = useState(null)
  // A lesson conversation's latest state from the backend (`lesson.state`); null otherwise.
  const [lesson, setLesson] = useState(null)
  const startingRef = useRef(false)
  const [activeSeconds, setActiveSeconds] = useState(0)
  const [durationWarning, setDurationWarning] = useState('')
  const timingRef = useRef(null)
  const speechTimeRef = useRef(null)
  const mediaTimeRef = useRef(null)
  const resetWaiterRef = useRef(null)
  const resettingRef = useRef(false)
  const databaseIdRef = useRef(databaseSessionId)
  if (!timingRef.current) {
    let storage
    try { storage = window.localStorage } catch { /* timing works without storage */ }
    timingRef.current = new ActiveTimeSync({
      send: emit, storage, onChange: setActiveSeconds, onWarning: setDurationWarning,
      sample: () => { playerRef.current?.sample(); mediaTimeRef.current?.sample() },
      onWriterLost: () => { cancelVoice(); stopPlayback(); socketRef.current?.close() },
    })
    speechTimeRef.current = new ConfirmedSpeechTime((start, end) => timingRef.current.add(start, end))
  }

  function timingBoundary() { timingRef.current.checkpoint() }

  useEffect(() => { audioSettingsRef.current = audio })

  // A gain change applies to the live microphone straight away.
  const micGain = audio.micGain ?? MIC_GAIN.default
  useEffect(() => { micGainRef.current?.setGain(micGain) }, [micGain])

  // The server applies a new speed from the tutor's next reply.
  const speechSpeed = audio.speechSpeed ?? 1
  useEffect(() => {
    if (connection === 'connected') emit('preferences.update', { speech_speed: speechSpeed })
  // emit reads the live socket.
  // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [speechSpeed, connection])

  function emit(type, fields = {}) {
    if (socketRef.current?.readyState === WebSocket.OPEN) {
      socketRef.current.send(JSON.stringify({ type, protocol_version: PROTOCOL_VERSION, session_id: sessionRef.current?.session_id, ...fields }))
    }
  }

  function prepareAudio() {
    const AudioContext = window.AudioContext || window.webkitAudioContext
    if (!AudioContext) return
    if (!contextRef.current || contextRef.current.state === 'closed') contextRef.current = new AudioContext()
    // Call from the click/key gesture before waiting for network or microphone.
    void contextRef.current.resume().catch(() => {})
  }

  function stopPlayback() {
    playerRef.current?.stop()
    playerRef.current = null
    mediaTimeRef.current?.dispose()
    mediaTimeRef.current = null
    if (audioRef.current) {
      audioRef.current.onended = null
      audioRef.current.onerror = null
      audioRef.current.pause()
      audioRef.current = null
    }
    releasePlaybackGate()
    setPlayingId(null)
    timingBoundary()
  }

  function saveReplyAudio(turn) {
    if (!turn.chunks.length) return
    const url = URL.createObjectURL(pcmWav(turn.chunks, turn.sampleRate))
    urlsRef.current.push(url)
    while (urlsRef.current.length > 20) {
      const expired = urlsRef.current.shift()
      URL.revokeObjectURL(expired)
      setMessages(current => current.map(item => ({ ...item, audio: item.audio?.filter(value => value !== expired) })))
    }
    setMessages(current => current.map(item => item.id === turn.id ? { ...item, audio: [url] } : item))
    turn.chunks = []
  }

  // Stop just this spoken reply and let the learner take the next turn. If the
  // server is still producing it, cancel that turn so late chunks cannot resume
  // playback or keep input locked. Already received text and audio remain usable.
  function stopSpeaking(messageId) {
    if (audioRef.current?.replyId === messageId) {
      stopPlayback()
    } else {
      const turn = activeRef.current
      if (!turn || turn.id !== messageId || playerRef.current !== turn.player) return
      saveReplyAudio(turn)
      stopPlayback()
      turn.playbackDone = true
      reveal(turn)
      if (!turn.serverDone) {
        turn.failed = true
        emit('turn.cancel', { turn_id: turn.id })
        if (!turn.textDone) {
          setMessages(current => current.map(item => item.id === turn.id ? { ...item, incomplete: true } : item))
        }
      }
      emit('playback.ended', { turn_id: turn.id, client_ts_ms: performance.now() })
      activeRef.current = null
      inputRef.current = null
      busyRef.current = false
      releaseReplyHold()
    }
    setStatus(voiceActiveRef.current ? (mutedRef.current ? 'muted' : echoBlockedRef.current ? 'resuming' : 'listening') : 'ready')
    flushDeferredSpeech()
  }

  function detectorFailure(detector, error) {
    if (detectorRef.current !== detector) return
    cancelVoice()
    fail(error.message || 'Speech detection could not resume. Start the conversation again.')
  }

  function holdInputForReply() {
    if (!voiceActiveRef.current || replyHoldRef.current) return
    replyHoldRef.current = true
    setMicHeld(true)
    userSpeakingRef.current = false
    const detector = detectorRef.current
    if (detector) void detector.setSuppressed(true).catch(error => detectorFailure(detector, error))
  }

  function releaseReplyHold() {
    if (!replyHoldRef.current) return
    replyHoldRef.current = false
    setMicHeld(false)
    // While the echo tail runs, the playback gate reopens the microphone instead.
    const detector = detectorRef.current
    if (detector && voiceActiveRef.current && !echoBlockedRef.current) {
      void detector.setSuppressed(mutedRef.current).catch(error => detectorFailure(detector, error))
    }
  }

  function blockPlaybackInput() {
    speechTimeRef.current.reset()
    timingBoundary()
    clearTimeout(echoTimerRef.current)
    echoEpochRef.current += 1
    outputActiveRef.current = true
    echoBlockedRef.current = true
    userSpeakingRef.current = false
    const detector = detectorRef.current
    if (detector) void detector.setSuppressed(true).catch(error => detectorFailure(detector, error))
  }

  function releasePlaybackGate() {
    if (!outputActiveRef.current) return
    outputActiveRef.current = false
    const epoch = ++echoEpochRef.current
    clearTimeout(echoTimerRef.current)
    // The device may still have buffered output after Web Audio has drained.
    const deviceDelay = Math.min(1000, Math.max(0, (contextRef.current?.outputLatency || 0) * 1000))
    echoTimerRef.current = setTimeout(async () => {
      const detector = detectorRef.current
      try {
        if (detector && voiceActiveRef.current) await detector.setSuppressed(mutedRef.current || replyHoldRef.current)
        if (epoch !== echoEpochRef.current || outputActiveRef.current) return
        echoBlockedRef.current = false
        if (voiceActiveRef.current && !busyRef.current) setStatus(mutedRef.current ? 'muted' : 'listening')
      } catch (error) { detectorFailure(detector, error) }
    }, ECHO_TAIL_MS + deviceDelay)
  }

  // Cards follow the same reveal gating as text, so they never show a hidden reply early.
  function reveal(turn) {
    const parts = hasCards(turn.parts) ? turn.parts : undefined
    setMessages(current => current.map(item => item.id === turn.id ? { ...item, text: turn.text, parts } : item))
  }

  function fail(text) {
    setError(text)
    stopPlayback()
    if (activeRef.current && !activeRef.current.serverDone) {
      const turn = activeRef.current
      turn.failed = true
      reveal(turn)
      setMessages(current => current.map(item => item.id === turn.id ? { ...item, incomplete: true } : item))
    }
    busyRef.current = false
    releaseReplyHold()
    setStatus(voiceActiveRef.current ? (mutedRef.current ? 'muted' : echoBlockedRef.current ? 'resuming' : 'listening') : 'ready')
    flushDeferredSpeech()
  }

  function interruptReply() {
    const turn = activeRef.current
    stopPlayback()
    if (turn && (!turn.serverDone || !turn.playbackDone)) {
      turn.failed = true
      reveal(turn)
      setMessages(current => current.map(item => item.id === turn.id ? { ...item, incomplete: true } : item))
    }
    activeRef.current = null
    inputRef.current = null
    busyRef.current = false
    releaseReplyHold()
    // Also invalidates a transcription before the server has assigned a turn ID.
    emit('input.cancel')
  }

  function finish(turn) {
    if (activeRef.current !== turn || !turn.serverDone || !turn.playbackDone) return
    busyRef.current = false
    releaseReplyHold()
    setStatus(voiceActiveRef.current ? (mutedRef.current ? 'muted' : echoBlockedRef.current ? 'resuming' : 'listening') : 'ready')
    setPlayingId(null)
    flushDeferredSpeech()
  }

  function flushDeferredSpeech() {
    const deferred = deferredSpeechRef.current
    deferredSpeechRef.current = null
    if (deferred && voiceActiveRef.current) void sendPendingSpeech(deferred)
  }

  function stopSilenceConfirmation() {
    clearTimeout(silenceTimerRef.current)
    clearInterval(silenceTickerRef.current)
    silenceTimerRef.current = null
    silenceTickerRef.current = null
    silencePausedRef.current = false
    setSilencePaused(false)
    setSilenceCountdown(0)
  }

  // Holds the heard speech without sending it; speaking again or Resume restarts the countdown.
  function pausePendingSpeech() {
    if (!pendingSpeechRef.current || !silenceTimerRef.current) return
    clearTimeout(silenceTimerRef.current)
    clearInterval(silenceTickerRef.current)
    silenceTimerRef.current = null
    silenceTickerRef.current = null
    silencePausedRef.current = true
    setSilencePaused(true)
    setStatus('paused')
  }

  function resumePendingSpeech() {
    if (silencePausedRef.current) startSilenceConfirmation()
  }

  function sendPendingSpeechNow() {
    const pending = pendingSpeechRef.current
    clearSilenceConfirmation()
    if (pending) void sendPendingSpeech(pending)
  }

  function clearSilenceConfirmation() {
    stopSilenceConfirmation()
    pendingSpeechRef.current = null
  }

  function cancelPendingSpeech() {
    clearSilenceConfirmation()
    setTurnStartedAt(null)
    inputRef.current = null
    if (voiceActiveRef.current && !mutedRef.current && !busyRef.current && !echoBlockedRef.current) setStatus('listening')
  }

  async function setInputMuted(value) {
    if (value) {
      speechTimeRef.current.reset(); timingBoundary()
      // Muting must not lose speech already heard and waiting in the send countdown.
      if (pendingSpeechRef.current) sendPendingSpeechNow()
    }
    mutedRef.current = value
    setMuted(value)
    const detector = detectorRef.current
    if (detector) await detector.setSuppressed(value || echoBlockedRef.current || replyHoldRef.current)
    if (voiceActiveRef.current && !busyRef.current) {
      setStatus(value ? 'muted' : echoBlockedRef.current ? 'speaking' : 'listening')
    }
  }

  function toggleMute() {
    if (!voiceActiveRef.current) return
    void setInputMuted(!mutedRef.current).catch(error => fail(error.message || 'The microphone could not be muted.'))
  }

  function queueSpeechForConfirmation(samples, socket, isCurrent) {
    const pending = pendingSpeechRef.current ?? {
      chunks: [], sampleCount: 0, captureId: crypto.randomUUID(), socket, isCurrent,
    }
    if (pending.sampleCount + samples.length > MAX_SPEECH_SAMPLES) {
      stopConversation()
      setError('Please finish your message within two minutes so your speech can be sent.')
      return
    }
    pending.chunks.push(samples)
    pending.sampleCount += samples.length
    pendingSpeechRef.current = pending
    startSilenceConfirmation()
  }

  function startSilenceConfirmation() {
    stopSilenceConfirmation()
    if (!pendingSpeechRef.current) return
    const startedAt = performance.now()
    const updateCountdown = () => {
      const remaining = Math.max(0, SILENCE_CONFIRMATION_MS - (performance.now() - startedAt))
      setSilenceCountdown(remaining)
      if (remaining <= 0) clearInterval(silenceTickerRef.current)
    }
    updateCountdown()
    setStatus('confirming')
    silenceTickerRef.current = setInterval(updateCountdown, 50)
    silenceTimerRef.current = setTimeout(() => {
      const pending = pendingSpeechRef.current
      clearSilenceConfirmation()
      if (pending) void sendPendingSpeech(pending)
    }, SILENCE_CONFIRMATION_MS)
  }

  async function sendPendingSpeech({ chunks, sampleCount, captureId, socket, isCurrent }) {
    if (!isCurrent() || socket.readyState !== WebSocket.OPEN) return
    // The learner's message is done once it leaves the countdown, even if it waits for Mira.
    setTurnStartedAt(null)
    if (busyRef.current && !submittingSpeechRef.current) {
      // A reply is still transcribing/thinking: queue this speech behind it instead of cancelling it.
      const queued = deferredSpeechRef.current
      deferredSpeechRef.current = queued
        ? { ...queued, chunks: [...queued.chunks, ...chunks], sampleCount: queued.sampleCount + sampleCount }
        : { chunks, sampleCount, captureId, socket, isCurrent }
      // The countdown left 'confirming' behind; show that Mira is still on her reply.
      setStatus('queued')
      return
    }
    submittingSpeechRef.current = true
    busyRef.current = true
    holdInputForReply()
    setStatus('transcribing')
    try {
      // VAD finishes a separate segment at each pause. Join only once, when the
      // learner finishes the whole message, so resumed speech keeps its prefix.
      const samples = new Float32Array(sampleCount)
      let offset = 0
      for (const chunk of chunks) {
        samples.set(chunk, offset)
        offset += chunk.length
      }
      const data = await speechWav(samples).arrayBuffer()
      if (!isCurrent() || socket.readyState !== WebSocket.OPEN) {
        submittingSpeechRef.current = false
        busyRef.current = false
        releaseReplyHold()
        if (isCurrent()) setStatus(mutedRef.current ? 'muted' : 'listening')
        return
      }
      inputRef.current = captureId
      emit('capture.start', { capture_id: captureId, mode: 'batch', mime_type: 'audio/wav' })
      socket.send(encodeRecording(captureId, data))
      submittingSpeechRef.current = false
      // The microphone stays open: the learner can still interrupt before playback, and the
      // playback gate ignores Mira's own audio, so nobody has to unmute after each reply.
    } catch (sendError) {
      submittingSpeechRef.current = false
      if (isCurrent()) fail(sendError.message || 'Your speech could not be sent. Please try again.')
    }
  }

  function ensurePlayer(turn) {
    if (turn.player || turn.blocked) return
    const context = contextRef.current
    if (!context || context.state !== 'running') {
      turn.blocked = true
      turn.playbackDone = true
      reveal(turn)
      notify.info('Tap “Play reply” to listen. Your browser paused automatic playback.')
      return
    }
    turn.playbackDone = false
    turn.player = new PcmPlayer(context, {
      onInterval: (start, end) => timingRef.current.add(start, end),
      onBoundary: timingBoundary,
      onBeforeStart: blockPlaybackInput,
      onStarted: () => {
        if (activeRef.current !== turn) return
        turn.visible = true
        reveal(turn)
        setPlayingId(turn.id)
        setStatus('speaking')
        emit('playback.started', { turn_id: turn.id, client_ts_ms: performance.now() })
      },
      onEnded: () => {
        if (activeRef.current !== turn) return
        releasePlaybackGate()
        if (playerRef.current === turn.player) playerRef.current = null
        turn.playbackDone = true
        emit('playback.ended', { turn_id: turn.id, client_ts_ms: performance.now() })
        finish(turn)
      },
      onUnderrun: () => console.debug('voice.playback.underrun', { turn_id: turn.id }),
    })
    playerRef.current = turn.player
  }

  function handleMessage(event) {
    if (event.data instanceof ArrayBuffer) {
      try {
        const frame = decodeReply(event.data)
        const turn = activeRef.current
        if (!turn || turn.id !== frame.turnId || frame.seq <= turn.lastSeq || turn.failed) return
        turn.lastSeq = frame.seq
        if (turn.bytes + frame.pcm.byteLength > 16 * 1024 * 1024) throw new Error('The speech reply exceeded its audio limit.')
        turn.bytes += frame.pcm.byteLength
        turn.chunks.push(frame.pcm)
        ensurePlayer(turn)
        if (turn.player && !turn.blocked) {
          try { turn.player.append(frame.pcm, turn.sampleRate) } catch {
            turn.player.stop()
            releasePlaybackGate()
            turn.blocked = true
            turn.playbackDone = true
            reveal(turn)
            notify.info('Tap “Play reply” to listen. Audio playback was paused.')
          }
        }
      } catch (audioError) { fail(audioError.message) }
      return
    }
    let payload
    try { payload = JSON.parse(event.data) } catch { fail('The reply could not be read. Please try again.'); return }
    if (payload.type === 'session.duration.saved') {
      if (!timingRef.current.matches(payload)) return
      timingRef.current.acknowledge(payload)
      if (payload.final && payload.action === 'session.reset') {
        vocabularyPendingRef.current = false
        setVocabularyRegenerating(false)
        setVocabularyNotice(null)
        resetWaiterRef.current?.(true)
        setMessages([])
        setSessionPerformance(null)
        setVocabulary(null)
        urlsRef.current.forEach(url => URL.revokeObjectURL(url))
        urlsRef.current = []
        activeRef.current = null
      }
    } else if (payload.type === 'session.duration.error') {
      timingRef.current.error(payload)
      resetWaiterRef.current?.(false)
    } else if (payload.type === 'status') {
      if (payload.capture_id && payload.capture_id !== inputRef.current) return
      if (payload.message) fail(payload.message)
      else if (!mutedRef.current && !echoBlockedRef.current && !userSpeakingRef.current && (!busyRef.current || !['ready', 'listening'].includes(payload.state))) {
        setStatus(payload.state === 'ready' && voiceActiveRef.current ? 'listening' : payload.state)
      }
    } else if (payload.type === 'transcript.final') {
      if (payload.capture_id && payload.capture_id !== inputRef.current) return
      setMessages(current => [...current, { id: payload.turn_id, role: 'user', text: payload.text, voice: true }])
    } else if (payload.type === 'turn.started') {
      if (userSpeakingRef.current || (payload.input_id && payload.input_id !== inputRef.current)) {
        emit('turn.cancel', { turn_id: payload.turn_id })
        return
      }
      stopPlayback()
      const turn = { id: payload.turn_id, text: '', parts: [], lastTextSeq: -1, chunks: [], bytes: 0, lastSeq: -1, sampleRate: sessionRef.current.output.sample_rate,
        visible: false, textDone: false, serverDone: false, playbackDone: true }
      activeRef.current = turn
      busyRef.current = true
      holdInputForReply()
      setMessages(current => [...current, { id: turn.id, role: 'assistant', text: '', audio: [] }])
    } else if (payload.type === 'session.titled') {
      setGeneratedTitle({ id: payload.database_session_id, title: payload.title, summary: payload.summary ?? null })
    } else if (payload.type === 'lesson.state') {
      if (payload.lesson && typeof payload.lesson === 'object') setLesson(payload.lesson)
    } else if (payload.type === 'vocabulary.suggestions') {
      setVocabulary(current => parseSuggestions(payload) ?? current)
    } else if (payload.type === 'vocabulary.regeneration') {
      const running = payload.status === 'running'
      vocabularyPendingRef.current = running
      setVocabularyRegenerating(running)
      setVocabularyNotice(payload.message ? { type: payload.status === 'error' ? 'error' : 'info', message: payload.message } : null)
    } else if (payload.type === 'performance.updated') {
      setSessionPerformance(payload.performance ?? null)
    } else if (payload.type === 'performance.failed') {
      // Keep the last good scores; the flag clears with the next update.
      setSessionPerformance(current => ({ ...current, failed: true }))
    } else if (payload.type === 'session.error') {
      fail(payload.message || 'Could not start the voice session.')
    } else {
      const turn = activeRef.current
      if (!turn || turn.id !== payload.turn_id || turn.failed) return
      // A completed turn is final: late text or cards cannot change it.
      if (turn.serverDone && payload.type.startsWith('assistant.')) return
      if (payload.type === 'assistant.text.delta') {
        if (Number.isInteger(payload.seq)) {
          if (payload.seq <= turn.lastTextSeq) return
          turn.lastTextSeq = payload.seq
        }
        turn.text += payload.text
        turn.parts = addTextPart(turn.parts, payload.part_index, payload.text)
        if (turn.visible || turn.blocked) reveal(turn)
      } else if (payload.type === 'assistant.ui') {
        turn.parts = addCardPart(turn.parts, payload.part_index, payload.ui)
        if (turn.visible || turn.blocked) reveal(turn)
      } else if (payload.type === 'assistant.text.done') {
        turn.textDone = true
        turn.text = payload.text
        // The final snapshot is authoritative; a text-only snapshot never removes cards already shown.
        const parts = validateParts(payload.parts)
        if (parts) turn.parts = parts
        else if (!hasCards(turn.parts)) turn.parts = []
        if (turn.visible || turn.blocked) reveal(turn)
      } else if (payload.type === 'audio.start') {
        turn.sampleRate = payload.sample_rate
      } else if (payload.type === 'audio.end') {
        saveReplyAudio(turn)
        turn.player?.end()
      } else if (payload.type === 'turn.completed') {
        turn.serverDone = true
        if (!turn.player || turn.blocked) reveal(turn)
        finish(turn)
      } else if (payload.type === 'turn.error' || payload.type === 'turn.cancelled') {
        turn.failed = true
        fail(payload.message || 'The reply was interrupted.')
      }
    }
  }

  function connect() {
    if (socketRef.current?.readyState === WebSocket.OPEN && sessionRef.current) return Promise.resolve(socketRef.current)
    if (connectingRef.current) return connectingRef.current
    setError('')
    setConnection('connecting')
    const socket = new WebSocket(WS_URL)
    socket.binaryType = 'arraybuffer'
    socketRef.current = socket
    sessionRef.current = null
    const promise = new Promise((resolve, reject) => {
      let failure = ''
      const timeout = setTimeout(() => {
        failure = 'The voice API did not finish connecting. Check that the backend is running on port 8000.'
        socket.close()
      }, 15000)
      socket.onopen = () => {
        socket.send(JSON.stringify({ type: 'session.start', protocol_version: PROTOCOL_VERSION, resume_token: resumeRef.current,
          ...(databaseIdRef.current ? { database_session_id: databaseIdRef.current } : {}),
          capabilities: { ui_cards: true },
          preferences: { speech_speed: audioSettingsRef.current.speechSpeed ?? 1 } }))
      }
      socket.onmessage = event => {
        if (socketRef.current !== socket) return
        if (typeof event.data === 'string') {
          let payload
          try { payload = JSON.parse(event.data) } catch { /* handled below */ }
          if (payload?.type === 'session.ready') {
            clearTimeout(timeout)
            if (payload.protocol_version !== PROTOCOL_VERSION) {
              failure = 'The frontend and backend voice versions do not match.'
              socket.close()
              return
            }
            sessionRef.current = payload
            databaseIdRef.current = payload.database_session_id ?? databaseIdRef.current
            timingRef.current.ready(payload)
            resumeRef.current = payload.resume_token
            connectingRef.current = null
            if (Array.isArray(payload.history)) {
              setMessages(current => current.length ? current : payload.history.map(item => {
                const parts = item.role === 'assistant' ? validateParts(item.parts) : null
                return { id: crypto.randomUUID(), role: item.role, text: item.text, ...(hasCards(parts) ? { parts } : {}) }
              }))
            }
            setSessionPerformance(payload.performance ?? null)
            setVocabulary(parseSuggestions(payload.vocabulary))
            setLesson(payload.lesson && typeof payload.lesson === 'object' ? payload.lesson : null)
            setPerformanceCadence(payload.performance_cadence ?? null)
            setConnection('connected')
            resolve(socket)
            return
          }
          if (payload?.type === 'session.error') {
            failure = payload.message
            clearTimeout(timeout)
            reject(new Error(failure))
            socket.close()
          }
        }
        handleMessage(event)
      }
      socket.onerror = () => { failure ||= 'Could not connect to the voice API. Check that the backend is running on port 8000.' }
      socket.onclose = () => {
        clearTimeout(timeout)
        const message = failure || 'The voice API disconnected.'
        reject(new Error(message))
        if (socketRef.current !== socket) return
        cancelVoice()
        stopPlayback()
        timingRef.current.detach()
        socketRef.current = null
        connectingRef.current = null
        sessionRef.current = null
        setConnection('disconnected')
        if (vocabularyPendingRef.current) {
          vocabularyPendingRef.current = false
          setVocabularyRegenerating(false)
          setVocabularyNotice({ type: 'error', message: 'Vocabulary regeneration was interrupted. Please try again.' })
        }
        // A close without a recorded failure is the server ending the session
        // (for example after inactivity). The next microphone or text action
        // reconnects through the normal connect path.
        fail(failure)
      }
    })
    connectingRef.current = promise
    return promise
  }

  async function regenerateVocabulary() {
    if (vocabularyPendingRef.current || resettingRef.current) return
    vocabularyPendingRef.current = true
    setVocabularyRegenerating(true)
    setVocabularyNotice(null)
    const generation = generationRef.current
    try {
      await connect()
      if (generation !== generationRef.current) return
      emit('vocabulary.regenerate')
    } catch {
      vocabularyPendingRef.current = false
      setVocabularyRegenerating(false)
      setVocabularyNotice({ type: 'error', message: 'Could not regenerate vocabulary. Please try again.' })
    }
  }

  async function sendText(text) {
    const value = text.trim()
    if (!value || value.length > 2000 || busyRef.current || voiceActiveRef.current || startingRef.current) return false
    prepareAudio()
    busyRef.current = true
    const generation = generationRef.current
    try {
      await connect()
      if (generation !== generationRef.current) return false
      if (!await timingRef.current.waitForRecovery()) {
        busyRef.current = false
        setDurationWarning('Your recovered practice time is still waiting to save. Try sending again shortly.')
        return false
      }
      if (generation !== generationRef.current) return false
      stopPlayback()
      setError('')
      setStatus('thinking')
      inputRef.current = crypto.randomUUID()
      emit('user.text', { text: value, request_id: inputRef.current })
      setMessages(current => [...current, { id: crypto.randomUUID(), role: 'user', text: value }])
      return true
    } catch (sendError) {
      if (generation === generationRef.current) fail(sendError.message)
      return false
    }
  }

  function cancelVoice() {
    speechTimeRef.current.reset()
    timingBoundary()
    voiceTokenRef.current += 1
    voiceActiveRef.current = false
    userSpeakingRef.current = false
    clearTimeout(echoTimerRef.current)
    echoEpochRef.current += 1
    echoBlockedRef.current = false
    outputActiveRef.current = false
    clearSilenceConfirmation()
    deferredSpeechRef.current = null
    submittingSpeechRef.current = false
    replyHoldRef.current = false
    setMicHeld(false)
    mutedRef.current = false
    setMuted(false)
    clearInterval(heartbeatRef.current)
    heartbeatRef.current = null
    const detector = detectorRef.current
    detectorRef.current = null
    streamRef.current?.getTracks().forEach(track => track.stop())
    streamRef.current = null
    micGainRef.current?.destroy()
    micGainRef.current = null
    if (detector) void detector.destroy().catch(() => {})
    startingRef.current = false
    setVoiceStarting(false)
    setRecording(false)
    setTurnStartedAt(null)
  }

  // Uses the chosen device from now on and reopens a live microphone on it. Only while
  // listening, so a reply in progress or speech waiting to be sent is never cut off.
  async function switchMicrophone(microphone) {
    audioSettingsRef.current = { ...audioSettingsRef.current, microphone }
    if (!voiceActiveRef.current || busyRef.current || startingRef.current || pendingSpeechRef.current) return false
    cancelVoice()
    await startConversation()
    return true
  }

  function stopConversation() {
    cancelVoice()
    interruptReply()
    setStatus('ready')
    void contextRef.current?.close().catch(() => {})
    contextRef.current = null
  }

  async function startConversation() {
    if (busyRef.current || voiceActiveRef.current || startingRef.current) return
    if (!navigator.mediaDevices?.getUserMedia) {
      setError('Microphone access requires a supported browser on localhost or HTTPS.')
      return
    }
    prepareAudio()
    startingRef.current = true
    setVoiceStarting(true)
    setError('')
    const generation = generationRef.current
    const token = ++voiceTokenRef.current
    let stream
    let detector
    const current = () => token === voiceTokenRef.current && generation === generationRef.current
    try {
      const socket = await connect()
      if (!current()) return
      if (!await timingRef.current.waitForRecovery()) throw new Error('Your recovered practice time is still waiting to save. Try starting the microphone again shortly.')
      if (!current()) return
      if (!sessionRef.current.capabilities?.batch_stt) throw new Error('Voice transcription is not configured on the backend. You can still type a message.')
      // `ideal` falls back to another microphone when the chosen one is unplugged.
      const microphone = audioSettingsRef.current.microphone
      stream = await navigator.mediaDevices.getUserMedia({ audio: {
        channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true,
        ...(microphone && microphone !== 'default' ? { deviceId: { ideal: microphone } } : {}),
      } })
      if (!current() || socket.readyState !== WebSocket.OPEN) {
        stream.getTracks().forEach(track => track.stop())
        return
      }
      streamRef.current = stream
      // Gain is best effort: without Web Audio the raw microphone stream is used.
      let detectorStream = stream
      try {
        micGainRef.current = createMicGain(contextRef.current, stream, audioSettingsRef.current.micGain ?? MIC_GAIN.default)
        detectorStream = micGainRef.current.stream
      } catch { micGainRef.current = null }
      stopPlayback()
      let speechSamples = 0
      let candidateSpeech = false
      detector = await createVoiceDetector({
        stream: detectorStream, audioContext: contextRef.current,
        onSpeechStart: () => {
          if (current() && !echoBlockedRef.current && !mutedRef.current && !replyHoldRef.current && !submittingSpeechRef.current) {
            // A pause holds until speech is confirmed real, so background noise cannot end it.
            if (!silencePausedRef.current) stopSilenceConfirmation()
            candidateSpeech = true
            speechSamples = 0
          }
        },
        onSpeechRealStart: () => {
          if (!current() || echoBlockedRef.current || mutedRef.current || replyHoldRef.current || submittingSpeechRef.current) return
          stopSilenceConfirmation()
          userSpeakingRef.current = true
          setTurnStartedAt(started => started ?? Date.now())
          // Only barge in on audible playback; a reply still being prepared must not be discarded.
          if (playerRef.current || outputActiveRef.current) interruptReply()
          setError('')
          setStatus('listening')
          speechTimeRef.current.confirm()
        },
        onVADMisfire: () => {
          speechTimeRef.current.reset()
          candidateSpeech = false
          if (!current() || echoBlockedRef.current || mutedRef.current || replyHoldRef.current || submittingSpeechRef.current) return
          // A rejected noise segment must not discard an earlier real segment, or end a pause.
          if (pendingSpeechRef.current && !silencePausedRef.current) startSilenceConfirmation()
        },
        onFrameProcessed: (probabilities, frame, timing) => {
          if (current() && !echoBlockedRef.current && !mutedRef.current && !replyHoldRef.current && !submittingSpeechRef.current) {
            speechTimeRef.current.frame(probabilities, frame, timing)
          }
          if (!current() || echoBlockedRef.current || mutedRef.current || !candidateSpeech) return
          speechSamples += frame.length
          if ((pendingSpeechRef.current?.sampleCount ?? 0) + speechSamples >= MAX_SPEECH_SAMPLES) {
            stopConversation()
            setError('Please finish your message within two minutes so your speech can be sent.')
          }
        },
        onSpeechEnd: async samples => {
          speechTimeRef.current.reset()
          timingBoundary()
          candidateSpeech = false
          if (!current() || echoBlockedRef.current || mutedRef.current || replyHoldRef.current || submittingSpeechRef.current || !userSpeakingRef.current) return
          userSpeakingRef.current = false
          queueSpeechForConfirmation(samples, socket, current)
        },
      })
      if (!current() || socket.readyState !== WebSocket.OPEN) {
        await detector.destroy()
        stream.getTracks().forEach(track => track.stop())
        return
      }
      detectorRef.current = detector
      if (echoBlockedRef.current || mutedRef.current || replyHoldRef.current) await detector.setSuppressed(true)
      if (!current()) { await detector.destroy(); return }
      voiceActiveRef.current = true
      setRecording(true)
      setStatus('listening')
      heartbeatRef.current = setInterval(() => emit('session.ping'), 15000)
    } catch (recordError) {
      stream?.getTracks().forEach(track => track.stop())
      if (detector) void detector.destroy().catch(() => {})
      if (!current()) return
      cancelVoice()
      fail(recordError.name === 'NotAllowedError'
        ? 'Allow microphone access in your browser, then try again. You can also type below.'
        : recordError.name === 'NotFoundError' ? 'No microphone was found. Connect one or type below.'
          : recordError.message || 'Could not start voice detection. Check your microphone and model assets.')
      void contextRef.current?.close().catch(() => {})
      contextRef.current = null
    } finally {
      if (current()) { startingRef.current = false; setVoiceStarting(false) }
    }
  }

  async function replay(item) {
    if (busyRef.current || startingRef.current) return
    if (audioRef.current?.replyId === item.id) {
      stopPlayback()
      setStatus(voiceActiveRef.current ? (mutedRef.current ? 'muted' : 'resuming') : 'ready')
      return
    }
    stopPlayback()
    const generation = generationRef.current
    try {
      if (!sessionRef.current || socketRef.current?.readyState !== WebSocket.OPEN) await connect()
      if (generation !== generationRef.current) return
      if (timingRef.current.enabled && timingRef.current.recoveryTarget > timingRef.current.saved &&
          !await timingRef.current.waitForRecovery()) {
        setDurationWarning('Your recovered practice time is still waiting to save. Try playback again shortly.')
        return
      }
    } catch (error) { fail(error.message); return }
    if (generation !== generationRef.current) return
    const audio = new Audio(item.audio[0])
    audio.replyId = item.id
    audioRef.current = audio
    mediaTimeRef.current = new MediaPlaybackTime(audio,
      (start, end) => timingRef.current.add(start, end), timingBoundary)
    setPlayingId(item.id)
    // Replay uses HTMLAudio rather than PcmPlayer and needs the same echo gate.
    blockPlaybackInput()
    setStatus('speaking')
    audio.onended = () => {
      if (audioRef.current !== audio) return
      mediaTimeRef.current?.dispose()
      mediaTimeRef.current = null
      audioRef.current = null
      releasePlaybackGate()
      setPlayingId(null)
      setStatus(voiceActiveRef.current ? (mutedRef.current ? 'muted' : 'resuming') : 'ready')
    }
    audio.onerror = () => {
      if (audioRef.current !== audio) return
      stopPlayback()
      setStatus(voiceActiveRef.current ? (mutedRef.current ? 'muted' : 'resuming') : 'ready')
      notify.warning('Could not play the audio. You can still read the reply.')
    }
    audio.play().catch(() => audio.onerror?.())
  }

  function disconnect() {
    generationRef.current += 1
    cancelVoice()
    stopPlayback()
    timingBoundary()
    timingRef.current.detach()
    const socket = socketRef.current
    socketRef.current = null
    connectingRef.current = null
    sessionRef.current = null
    resumeRef.current = null
    if (socket) { socket.onmessage = null; socket.onerror = null; socket.close() }
    void contextRef.current?.close().catch(() => {})
    contextRef.current = null
    activeRef.current = null
    urlsRef.current.forEach(url => URL.revokeObjectURL(url))
    urlsRef.current = []
    busyRef.current = false
    setMessages([])
    setError('')
    setSessionPerformance(null)
    setVocabulary(null)
    vocabularyPendingRef.current = false
    setVocabularyRegenerating(false)
    setVocabularyNotice(null)
    setLesson(null)
    setConnection('disconnected')
    setStatus('ready')
  }

  async function reset() {
    if (resettingRef.current) return false
    resettingRef.current = true
    const generation = ++generationRef.current
    cancelVoice()
    interruptReply()
    busyRef.current = true
    const timing = timingRef.current
    try {
      if (!timing.enabled) {
        setDurationWarning('Reconnect before starting a new conversation so practice time can be saved.')
        return false
      }
      await timing.waitForSaved(1000)
      if (generation !== generationRef.current || socketRef.current?.readyState !== WebSocket.OPEN) return false
      return await new Promise(resolve => {
        const timeout = setTimeout(() => {
          resetWaiterRef.current = null
          setDurationWarning('The reset was not confirmed. Practice time is retained for recovery.')
          disconnect()
          resolve(false)
        }, 5000)
        resetWaiterRef.current = success => {
          clearTimeout(timeout)
          resetWaiterRef.current = null
          resolve(success)
        }
        emit('session.reset', { database_session_id: timing.id, duration_seconds: Math.floor(timing.clock.seconds) })
      })
    } finally {
      resettingRef.current = false
      if (generation === generationRef.current) busyRef.current = false
    }
  }

  // Open the session socket on entry so persisted history is displayed immediately.
  // Leaving a route releases browser resources, not the durable conversation.
  useEffect(() => {
    void connect().catch(() => {})
    let ticks = 0
    const refresh = setInterval(() => {
      timingRef.current.sample()
      setActiveSeconds(Math.floor(timingRef.current.clock.seconds))
      if (++ticks % 5 === 0) timingBoundary()
    }, 1000)
    const leaving = () => { disconnect() }
    window.addEventListener?.('pagehide', leaving)
    return () => {
      clearInterval(refresh)
      window.removeEventListener?.('pagehide', leaving)
      resetWaiterRef.current?.(false)
      disconnect()
    }
  // connect and disconnect are intentionally kept stable for this hook lifecycle.
  // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [databaseSessionId])

  return { messages, connection, status, recording, voiceStarting, error, activeSeconds, durationWarning, performance: sessionPerformance, performanceCadence, generatedTitle, vocabulary, vocabularyRegenerating, vocabularyNotice, regenerateVocabulary, lesson, playingId,
    silenceCountdown, silencePaused, silenceProgress: silenceCountdown > 0 ? Math.max(0, Math.min(100, ((SILENCE_CONFIRMATION_MS - silenceCountdown) / SILENCE_CONFIRMATION_MS) * 100)) : 0,
    muted, micHeld, turnStartedAt, sendText, startConversation, stopConversation, switchMicrophone, getMicLevel: () => micGainRef.current?.level() ?? null, toggleMute, cancelPendingSpeech, pausePendingSpeech, resumePendingSpeech, sendPendingSpeechNow, stopSpeaking, replay, reset,
    busy: busyRef.current }
}
