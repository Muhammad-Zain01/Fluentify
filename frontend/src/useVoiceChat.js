import { useEffect, useRef, useState } from 'react'
import { PcmPlayer } from './pcmPlayer'
import { createVoiceDetector } from './voiceDetector'
import { PROTOCOL_VERSION, decodeReply, encodeRecording, pcmWav, speechWav } from './voiceProtocol'

const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '')
const WS_URL = `${API_URL.replace(/^http/, 'ws')}/api/voice/ws`
const ECHO_TAIL_MS = 500

export default function useVoiceChat(notify) {
  const [messages, setMessages] = useState([])
  const [connection, setConnection] = useState('disconnected')
  const [status, setStatus] = useState('ready')
  const [recording, setRecording] = useState(false)
  const [error, setError] = useState('')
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
  const [voiceStarting, setVoiceStarting] = useState(false)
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
        if (detector && voiceActiveRef.current) await detector.setSuppressed(false)
        if (epoch !== echoEpochRef.current || outputActiveRef.current) return
        echoBlockedRef.current = false
        if (voiceActiveRef.current && !busyRef.current) setStatus('listening')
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
    setStatus(voiceActiveRef.current ? (echoBlockedRef.current ? 'resuming' : 'listening') : 'ready')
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
    setStatus(voiceActiveRef.current ? (echoBlockedRef.current ? 'resuming' : 'listening') : 'ready')
    setPlayingId(null)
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
      else if (!echoBlockedRef.current && !userSpeakingRef.current && (!busyRef.current || !['ready', 'listening'].includes(payload.state))) {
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
        const message = failure || 'The voice API disconnected. Reconnect to continue.'
        reject(new Error(message))
        if (socketRef.current !== socket) return
        socketRef.current = null
        connectingRef.current = null
        sessionRef.current = null
        cancelVoice()
        setConnection('disconnected')
        fail(message)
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
        onSpeechStart: () => { if (current() && !echoBlockedRef.current) { candidateSpeech = true; speechSamples = 0 } },
        onSpeechRealStart: () => {
          if (!current() || echoBlockedRef.current) return
          userSpeakingRef.current = true
          interruptReply()
          setError('')
          setStatus('listening')
        },
        onVADMisfire: () => { candidateSpeech = false },
        onFrameProcessed: (_probabilities, frame) => {
          if (!current() || echoBlockedRef.current || !candidateSpeech) return
          speechSamples += frame.length
          if (speechSamples >= 16000 * 120) {
            stopConversation()
            setError('Please pause at least once every two minutes so your speech can be sent.')
          }
        },
        onSpeechEnd: async samples => {
          candidateSpeech = false
          if (!current() || echoBlockedRef.current || !userSpeakingRef.current) return
          userSpeakingRef.current = false
          const captureId = crypto.randomUUID()
          inputRef.current = captureId
          busyRef.current = true
          setStatus('transcribing')
          try {
            const data = await speechWav(samples).arrayBuffer()
            if (!current() || inputRef.current !== captureId) return
            if (socket.readyState !== WebSocket.OPEN) throw new Error('The voice API disconnected before your speech could be sent.')
            emit('capture.start', { capture_id: captureId, mode: 'batch', mime_type: 'audio/wav' })
            socket.send(encodeRecording(captureId, data))
          } catch (sendError) { if (current()) fail(sendError.message || 'Your speech could not be sent. Please try again.') }
        },
      })
      if (!current() || socket.readyState !== WebSocket.OPEN) {
        await detector.destroy()
        stream.getTracks().forEach(track => track.stop())
        return
      }
      detectorRef.current = detector
      if (echoBlockedRef.current) await detector.setSuppressed(true)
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
      setStatus(voiceActiveRef.current ? 'resuming' : 'ready')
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
      setStatus(voiceActiveRef.current ? 'resuming' : 'ready')
    }
    audio.onerror = () => {
      if (audioRef.current !== audio) return
      stopPlayback()
      setStatus(voiceActiveRef.current ? 'resuming' : 'ready')
      notify.warning('Could not play the audio. You can still read the reply.')
    }
    audio.play().catch(() => audio.onerror?.())
  }

  function reset() {
    generationRef.current += 1
    emit('session.reset')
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
    setConnection('disconnected')
    setStatus('ready')
  }

  useEffect(() => () => { reset() }, [])

  return { messages, connection, status, recording, voiceStarting, error, playingId,
    sendText, startConversation, stopConversation, replay, reset,
    busy: busyRef.current }
}
