import { useEffect, useRef, useState } from 'react'
import { PcmPlayer } from './pcmPlayer'
import { createVoiceDetector } from './voiceDetector'
import { PROTOCOL_VERSION, decodeReply, encodeRecording, pcmWav, speechWav } from './voiceProtocol'
import { API_URL } from '../../lib/apiClient'

const WS_URL = `${API_URL.replace(/^http/, 'ws')}/api/voice/ws`
const ECHO_TAIL_MS = 500
// Time to think before a finished turn is sent; Enter or Send now skips it.
const SILENCE_CONFIRMATION_MS = 5000
const MAX_SPEECH_SAMPLES = 16000 * 120

export default function useVoiceChat(notify, databaseSessionId) {
  const [messages, setMessages] = useState([])
  const [connection, setConnection] = useState('disconnected')
  const [status, setStatus] = useState('ready')
  const [recording, setRecording] = useState(false)
  const [error, setError] = useState('')
  const [sessionPerformance, setSessionPerformance] = useState(null)
  const [playingId, setPlayingId] = useState(null)
  const socketRef = useRef(null)
  const connectingRef = useRef(null)
  const sessionRef = useRef(null)
  const resumeRef = useRef(null)
  const detectorRef = useRef(null)
  const streamRef = useRef(null)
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
  const submittingSpeechRef = useRef(false)
  const mutedRef = useRef(false)
  const [voiceStarting, setVoiceStarting] = useState(false)
  const [silenceCountdown, setSilenceCountdown] = useState(0)
  const [silencePaused, setSilencePaused] = useState(false)
  const silencePausedRef = useRef(false)
  const [muted, setMuted] = useState(false)
  const [performanceCadence, setPerformanceCadence] = useState(null)
  const startingRef = useRef(false)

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
    if (audioRef.current) {
      audioRef.current.onended = null
      audioRef.current.onerror = null
      audioRef.current.pause()
      audioRef.current = null
    }
    releasePlaybackGate()
    setPlayingId(null)
  }

  function detectorFailure(detector, error) {
    if (detectorRef.current !== detector) return
    cancelVoice()
    fail(error.message || 'Speech detection could not resume. Start the conversation again.')
  }

  function blockPlaybackInput() {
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
        if (detector && voiceActiveRef.current) await detector.setSuppressed(mutedRef.current)
        if (epoch !== echoEpochRef.current || outputActiveRef.current) return
        echoBlockedRef.current = false
        if (voiceActiveRef.current && !busyRef.current) setStatus(mutedRef.current ? 'muted' : 'listening')
      } catch (error) { detectorFailure(detector, error) }
    }, ECHO_TAIL_MS + deviceDelay)
  }

  function reveal(turn) {
    setMessages(current => current.map(item => item.id === turn.id ? { ...item, text: turn.text } : item))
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
    setStatus(voiceActiveRef.current ? (mutedRef.current ? 'muted' : echoBlockedRef.current ? 'resuming' : 'listening') : 'ready')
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
    // Also invalidates a transcription before the server has assigned a turn ID.
    emit('input.cancel')
  }

  function finish(turn) {
    if (activeRef.current !== turn || !turn.serverDone || !turn.playbackDone) return
    busyRef.current = false
    setStatus(voiceActiveRef.current ? (mutedRef.current ? 'muted' : echoBlockedRef.current ? 'resuming' : 'listening') : 'ready')
    setPlayingId(null)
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
    inputRef.current = null
    if (voiceActiveRef.current && !mutedRef.current && !busyRef.current && !echoBlockedRef.current) setStatus('listening')
  }

  async function setInputMuted(value) {
    mutedRef.current = value
    setMuted(value)
    const detector = detectorRef.current
    if (detector) await detector.setSuppressed(value || echoBlockedRef.current)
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
    if (!isCurrent() || mutedRef.current || socket.readyState !== WebSocket.OPEN) return
    submittingSpeechRef.current = true
    busyRef.current = true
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
      if (!isCurrent() || mutedRef.current || socket.readyState !== WebSocket.OPEN) {
        submittingSpeechRef.current = false
        busyRef.current = false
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
    if (payload.type === 'status') {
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
      const turn = { id: payload.turn_id, text: '', chunks: [], bytes: 0, lastSeq: -1, sampleRate: sessionRef.current.output.sample_rate,
        visible: false, serverDone: false, playbackDone: true }
      activeRef.current = turn
      busyRef.current = true
      setMessages(current => [...current, { id: turn.id, role: 'assistant', text: '', audio: [] }])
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
      if (payload.type === 'assistant.text.delta') {
        turn.text += payload.text
        if (turn.visible || turn.blocked) reveal(turn)
      } else if (payload.type === 'assistant.text.done') {
        turn.text = payload.text
        if (turn.visible || turn.blocked) reveal(turn)
      } else if (payload.type === 'audio.start') {
        turn.sampleRate = payload.sample_rate
      } else if (payload.type === 'audio.end') {
        if (turn.chunks.length) {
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
          ...(databaseSessionId ? { database_session_id: databaseSessionId } : {}),
          input: { encoding: 'pcm_s16le', sample_rate: 16000 } }))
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
            resumeRef.current = payload.resume_token
            connectingRef.current = null
            if (Array.isArray(payload.history)) {
              setMessages(current => current.length ? current : payload.history.map(item => ({
                id: crypto.randomUUID(), role: item.role, text: item.text,
              })))
            }
            setSessionPerformance(payload.performance ?? null)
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
        socketRef.current = null
        connectingRef.current = null
        sessionRef.current = null
        cancelVoice()
        setConnection('disconnected')
        // A close without a recorded failure is the server ending the session
        // (for example after inactivity). The next microphone or text action
        // reconnects through the normal connect path.
        fail(failure)
      }
    })
    connectingRef.current = promise
    return promise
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
    voiceTokenRef.current += 1
    voiceActiveRef.current = false
    userSpeakingRef.current = false
    clearTimeout(echoTimerRef.current)
    echoEpochRef.current += 1
    echoBlockedRef.current = false
    outputActiveRef.current = false
    clearSilenceConfirmation()
    submittingSpeechRef.current = false
    mutedRef.current = false
    setMuted(false)
    clearInterval(heartbeatRef.current)
    heartbeatRef.current = null
    const detector = detectorRef.current
    detectorRef.current = null
    streamRef.current?.getTracks().forEach(track => track.stop())
    streamRef.current = null
    if (detector) void detector.destroy().catch(() => {})
    startingRef.current = false
    setVoiceStarting(false)
    setRecording(false)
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
      if (!sessionRef.current.capabilities?.batch_stt) throw new Error('Voice transcription is not configured on the backend. You can still type a message.')
      stream = await navigator.mediaDevices.getUserMedia({ audio: {
        channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true,
      } })
      if (!current() || socket.readyState !== WebSocket.OPEN) {
        stream.getTracks().forEach(track => track.stop())
        return
      }
      streamRef.current = stream
      stopPlayback()
      let speechSamples = 0
      let candidateSpeech = false
      detector = await createVoiceDetector({
        stream, audioContext: contextRef.current,
        onSpeechStart: () => {
          if (current() && !echoBlockedRef.current && !mutedRef.current && !submittingSpeechRef.current) {
            // A pause holds until speech is confirmed real, so background noise cannot end it.
            if (!silencePausedRef.current) stopSilenceConfirmation()
            candidateSpeech = true
            speechSamples = 0
          }
        },
        onSpeechRealStart: () => {
          if (!current() || echoBlockedRef.current || mutedRef.current || submittingSpeechRef.current) return
          stopSilenceConfirmation()
          userSpeakingRef.current = true
          interruptReply()
          setError('')
          setStatus('listening')
        },
        onVADMisfire: () => {
          candidateSpeech = false
          if (!current() || echoBlockedRef.current || mutedRef.current || submittingSpeechRef.current) return
          // A rejected noise segment must not discard an earlier real segment, or end a pause.
          if (pendingSpeechRef.current && !silencePausedRef.current) startSilenceConfirmation()
        },
        onFrameProcessed: (_probabilities, frame) => {
          if (!current() || echoBlockedRef.current || mutedRef.current || !candidateSpeech) return
          speechSamples += frame.length
          if ((pendingSpeechRef.current?.sampleCount ?? 0) + speechSamples >= MAX_SPEECH_SAMPLES) {
            stopConversation()
            setError('Please finish your message within two minutes so your speech can be sent.')
          }
        },
        onSpeechEnd: async samples => {
          candidateSpeech = false
          if (!current() || echoBlockedRef.current || mutedRef.current || submittingSpeechRef.current || !userSpeakingRef.current) return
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
      if (echoBlockedRef.current || mutedRef.current) await detector.setSuppressed(true)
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

  function replay(item) {
    if (busyRef.current || startingRef.current) return
    if (audioRef.current?.replyId === item.id) {
      stopPlayback()
      setStatus(voiceActiveRef.current ? (mutedRef.current ? 'muted' : 'resuming') : 'ready')
      return
    }
    stopPlayback()
    const audio = new Audio(item.audio[0])
    audio.replyId = item.id
    audioRef.current = audio
    setPlayingId(item.id)
    // Replay uses HTMLAudio rather than PcmPlayer and needs the same echo gate.
    blockPlaybackInput()
    setStatus('speaking')
    audio.onended = () => {
      if (audioRef.current !== audio) return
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
    const socket = socketRef.current
    socketRef.current = null
    connectingRef.current = null
    sessionRef.current = null
    resumeRef.current = null
    if (socket) { socket.onmessage = null; socket.onerror = null; socket.close() }
    cancelVoice()
    stopPlayback()
    void contextRef.current?.close().catch(() => {})
    contextRef.current = null
    activeRef.current = null
    urlsRef.current.forEach(url => URL.revokeObjectURL(url))
    urlsRef.current = []
    busyRef.current = false
    setMessages([])
    setError('')
    setSessionPerformance(null)
    setConnection('disconnected')
    setStatus('ready')
  }

  function reset() {
    emit('session.reset')
    disconnect()
  }

  // Open the session socket on entry so persisted history is displayed immediately.
  // Leaving a route releases browser resources, not the durable conversation.
  useEffect(() => {
    void connect().catch(() => {})
    return () => { disconnect() }
  // connect and disconnect are intentionally kept stable for this hook lifecycle.
  // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [databaseSessionId])

  return { messages, connection, status, recording, voiceStarting, error, performance: sessionPerformance, performanceCadence, playingId,
    silenceCountdown, silencePaused, silenceProgress: silenceCountdown > 0 ? Math.max(0, Math.min(100, ((SILENCE_CONFIRMATION_MS - silenceCountdown) / SILENCE_CONFIRMATION_MS) * 100)) : 0,
    muted, sendText, startConversation, stopConversation, toggleMute, cancelPendingSpeech, pausePendingSpeech, resumePendingSpeech, sendPendingSpeechNow, replay, reset,
    busy: busyRef.current }
}
