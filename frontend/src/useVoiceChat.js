import { useEffect, useRef, useState } from 'react'
import { PcmPlayer } from './pcmPlayer'
import { PROTOCOL_VERSION, decodeReply, encodeRecording, pcmWav } from './voiceProtocol'

const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '')
const WS_URL = `${API_URL.replace(/^http/, 'ws')}/api/voice/ws`

export default function useVoiceChat(notify) {
  const [messages, setMessages] = useState([])
  const [connection, setConnection] = useState('disconnected')
  const [status, setStatus] = useState('ready')
  const [recording, setRecording] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const [error, setError] = useState('')
  const [playingId, setPlayingId] = useState(null)
  const socketRef = useRef(null)
  const connectingRef = useRef(null)
  const sessionRef = useRef(null)
  const resumeRef = useRef(null)
  const recorderRef = useRef(null)
  const streamRef = useRef(null)
  const contextRef = useRef(null)
  const playerRef = useRef(null)
  const audioRef = useRef(null)
  const activeRef = useRef(null)
  const urlsRef = useRef([])
  const busyRef = useRef(false)
  const generationRef = useRef(0)
  const recordTimerRef = useRef(null)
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
      audioRef.current.pause()
      audioRef.current = null
    }
    setPlayingId(null)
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
    setStatus('ready')
  }

  function finish(turn) {
    if (activeRef.current !== turn || !turn.serverDone || !turn.playbackDone) return
    busyRef.current = false
    setStatus('ready')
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
      onStarted: () => {
        if (activeRef.current !== turn) return
        turn.visible = true
        reveal(turn)
        setPlayingId(turn.id)
        setStatus('speaking')
        emit('playback.started', { turn_id: turn.id, client_ts_ms: performance.now() })
      },
      onEnded: () => {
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
      if (payload.message) fail(payload.message)
      else if (!busyRef.current || !['ready', 'listening'].includes(payload.state)) setStatus(payload.state)
    } else if (payload.type === 'transcript.final') {
      setMessages(current => [...current, { id: payload.turn_id, role: 'user', text: payload.text, voice: true }])
    } else if (payload.type === 'turn.started') {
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
      if (!turn || turn.id !== payload.turn_id) return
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
        cancelRecording()
        setConnection('disconnected')
        fail(message)
      }
    })
    connectingRef.current = promise
    return promise
  }

  async function sendText(text) {
    const value = text.trim()
    if (!value || value.length > 2000 || busyRef.current || recorderRef.current || startingRef.current) return false
    prepareAudio()
    busyRef.current = true
    const generation = generationRef.current
    try {
      await connect()
      if (generation !== generationRef.current) return false
      stopPlayback()
      setError('')
      setStatus('thinking')
      emit('user.text', { text: value, request_id: crypto.randomUUID() })
      setMessages(current => [...current, { id: crypto.randomUUID(), role: 'user', text: value }])
      return true
    } catch (sendError) {
      if (generation === generationRef.current) fail(sendError.message)
      return false
    }
  }

  function cancelRecording() {
    clearInterval(recordTimerRef.current)
    if (recorderRef.current) {
      recorderRef.current.onstop = null
      if (recorderRef.current.state === 'recording') recorderRef.current.stop()
      recorderRef.current = null
    }
    streamRef.current?.getTracks().forEach(track => track.stop())
    streamRef.current = null
    startingRef.current = false
    setRecording(false)
    setSeconds(0)
  }

  function stopRecording() {
    clearInterval(recordTimerRef.current)
    if (recorderRef.current?.state === 'recording') recorderRef.current.stop()
  }

  async function startRecording() {
    if (busyRef.current || recorderRef.current || startingRef.current) return
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      setError('Microphone recording requires a supported browser on localhost or HTTPS.')
      return
    }
    prepareAudio()
    startingRef.current = true
    const generation = generationRef.current
    let stream
    try {
      const socket = await connect()
      if (generation !== generationRef.current) return
      if (!sessionRef.current.capabilities?.batch_stt) throw new Error('Voice transcription is not configured on the backend. You can still type a message.')
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
      if (generation !== generationRef.current || socket.readyState !== WebSocket.OPEN) {
        stream.getTracks().forEach(track => track.stop())
        return
      }
      streamRef.current = stream
      stopPlayback()
      const recorder = new MediaRecorder(stream)
      const chunks = []
      const captureId = crypto.randomUUID()
      recorderRef.current = recorder
      emit('capture.start', { capture_id: captureId, mode: 'batch', mime_type: recorder.mimeType })
      recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data) }
      recorder.onstop = async () => {
        clearInterval(recordTimerRef.current)
        stream.getTracks().forEach(track => track.stop())
        streamRef.current = null
        recorderRef.current = null
        setRecording(false)
        const blob = new Blob(chunks, { type: recorder.mimeType })
        if (blob.size < 2000) {
          emit('capture.stop', { capture_id: captureId })
          setStatus('ready')
          notify.info('That was a little short. Try speaking for a few seconds.')
          return
        }
        busyRef.current = true
        setStatus('transcribing')
        try {
          const data = await blob.arrayBuffer()
          if (generation !== generationRef.current) return
          if (socket.readyState !== WebSocket.OPEN) throw new Error('The voice API disconnected before your recording could be sent.')
          socket.send(encodeRecording(captureId, data))
        } catch (sendError) { fail(sendError.message || 'Your recording could not be sent. Please try again.') }
      }
      recorder.start()
      setError('')
      setSeconds(0)
      setRecording(true)
      setStatus('listening')
      let elapsed = 0
      recordTimerRef.current = setInterval(() => {
        elapsed += 1
        setSeconds(elapsed)
        if (elapsed >= 60) stopRecording()
      }, 1000)
    } catch (recordError) {
      stream?.getTracks().forEach(track => track.stop())
      if (generation !== generationRef.current) return
      cancelRecording()
      fail(recordError.name === 'NotAllowedError'
        ? 'Allow microphone access in your browser, then try again. You can also type below.'
        : recordError.name === 'NotFoundError' ? 'No microphone was found. Connect one or type below.'
          : recordError.message || 'Could not start recording. Check your microphone and backend connection.')
    } finally {
      if (generation === generationRef.current) startingRef.current = false
    }
  }

  function replay(item) {
    if (busyRef.current || recorderRef.current || startingRef.current) return
    if (playingId === item.id) { stopPlayback(); return }
    stopPlayback()
    const audio = new Audio(item.audio[0])
    audioRef.current = audio
    setPlayingId(item.id)
    audio.onended = () => { if (audioRef.current === audio) { audioRef.current = null; setPlayingId(null) } }
    audio.play().catch(() => { stopPlayback(); notify.warning('Could not play the audio. You can still read the reply.') })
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
    cancelRecording()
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

  return { messages, connection, status, recording, seconds, error, playingId,
    sendText, startRecording, stopRecording, replay, reset,
    busy: status !== 'ready' && status !== 'listening' }
}
