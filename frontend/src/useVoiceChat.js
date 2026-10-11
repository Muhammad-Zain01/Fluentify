import { useEffect, useRef, useState } from 'react'

const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '')
const WS_URL = `${API_URL.replace(/^http/, 'ws')}/api/voice/ws`

export default function useVoiceChat(notify) {
  const [messages, setMessages] = useState([])
  const [connection, setConnection] = useState('disconnected')
  const [status, setStatus] = useState('ready')
  const [recording, setRecording] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const [muted, setMuted] = useState(false)
  const [error, setError] = useState('')
  const [playingId, setPlayingId] = useState(null)
  const socketRef = useRef(null)
  const connectingRef = useRef(null)
  const recorderRef = useRef(null)
  const streamRef = useRef(null)
  const busyRef = useRef(false)
  const mutedRef = useRef(false)
  const audioRef = useRef(null)
  const queueRef = useRef([])
  const urlsRef = useRef([])
  const audioEndedRef = useRef(true)
  const replyIdRef = useRef(null)
  const generationRef = useRef(0)
  const recordTimerRef = useRef(null)
  const startingRef = useRef(false)
  const playbackBlockedRef = useRef(false)

  function stopPlayback() {
    if (audioRef.current) {
      audioRef.current.onended = null
      audioRef.current.onerror = null
      audioRef.current.pause()
      audioRef.current = null
    }
    queueRef.current = []
    setPlayingId(null)
  }

  function finishTurn() {
    if (audioEndedRef.current && !audioRef.current && !queueRef.current.length) {
      busyRef.current = false
      setStatus('ready')
    }
  }

  function playNext() {
    const next = queueRef.current.shift()
    if (!next) {
      audioRef.current = null
      setPlayingId(null)
      finishTurn()
      return
    }
    const audio = new Audio(next.url)
    audioRef.current = audio
    setPlayingId(next.id)
    audio.onended = playNext
    audio.onerror = () => {
      playbackBlockedRef.current = true
      stopPlayback()
      finishTurn()
      notify.warning('Could not play the audio. You can still read the reply.')
    }
    audio.play().catch(() => {
      if (audioRef.current !== audio) return
      playbackBlockedRef.current = true
      stopPlayback()
      finishTurn()
      notify.info('Tap “Play reply” to listen. Your browser paused automatic playback.')
    })
  }

  function fail(text) {
    setError(text)
    stopPlayback()
    audioEndedRef.current = true
    busyRef.current = false
    setStatus('ready')
  }

  function handleMessage(event) {
    if (event.data instanceof ArrayBuffer) {
      const id = replyIdRef.current
      if (!id) return
      const url = URL.createObjectURL(new Blob([event.data], { type: 'audio/wav' }))
      urlsRef.current.push(url)
      setMessages(current => current.map(item => item.id === id
        ? { ...item, audio: [...item.audio, url] } : item))
      if (!mutedRef.current && !playbackBlockedRef.current) {
        queueRef.current.push({ url, id })
        if (!audioRef.current) playNext()
      }
      return
    }
    let payload
    try { payload = JSON.parse(event.data) } catch { fail('The reply could not be read. Please try again.'); return }
    if (payload.type === 'status') {
      setStatus(payload.state)
    } else if (payload.type === 'transcript') {
      setMessages(current => [...current, { id: crypto.randomUUID(), role: 'user', text: payload.text, voice: true }])
    } else if (payload.type === 'reply') {
      const id = crypto.randomUUID()
      replyIdRef.current = id
      setMessages(current => [...current, { id, role: 'assistant', text: payload.text, audio: [] }])
    } else if (payload.type === 'audio_end') {
      audioEndedRef.current = true
      finishTurn()
    } else if (payload.type === 'empty') {
      audioEndedRef.current = true
      busyRef.current = false
      setStatus('ready')
      notify.info(payload.message)
    } else if (payload.type === 'error') {
      fail(payload.message || 'Something went wrong. Please try again.')
    }
  }

  function connect() {
    if (socketRef.current?.readyState === WebSocket.OPEN) return Promise.resolve(socketRef.current)
    if (connectingRef.current) return connectingRef.current
    setError('')
    setConnection('connecting')
    const socket = new WebSocket(WS_URL)
    socket.binaryType = 'arraybuffer'
    socketRef.current = socket
    const promise = new Promise((resolve, reject) => {
      const timeout = setTimeout(() => socket.close(), 10000)
      socket.onopen = () => {
        clearTimeout(timeout)
        if (socketRef.current !== socket) {
          socket.close()
          reject(new Error('Conversation reset'))
          return
        }
        connectingRef.current = null
        setConnection('connected')
        resolve(socket)
      }
      socket.onmessage = handleMessage
      socket.onerror = () => {
        setError('Could not connect to the voice API. Check that the backend is running on port 8000, then try again.')
      }
      socket.onclose = () => {
        clearTimeout(timeout)
        reject(new Error('Connection closed'))
        if (socketRef.current !== socket) return
        socketRef.current = null
        connectingRef.current = null
        cancelRecording()
        stopPlayback()
        audioEndedRef.current = true
        busyRef.current = false
        setConnection('disconnected')
        setStatus('ready')
        setError('The voice API is disconnected. Check the backend and try again.')
      }
    })
    connectingRef.current = promise
    return promise
  }

  function beginTurn(state) {
    stopPlayback()
    playbackBlockedRef.current = false
    audioEndedRef.current = false
    replyIdRef.current = null
    busyRef.current = true
    setError('')
    setStatus(state)
  }

  async function sendText(text) {
    const value = text.trim()
    if (!value || value.length > 2000 || busyRef.current || recorderRef.current || startingRef.current) return false
    busyRef.current = true
    const generation = generationRef.current
    try {
      const socket = await connect()
      if (generation !== generationRef.current) return false
      beginTurn('thinking')
      socket.send(JSON.stringify({ type: 'text', text: value }))
      setMessages(current => [...current, { id: crypto.randomUUID(), role: 'user', text: value }])
      return true
    } catch {
      if (generation === generationRef.current) busyRef.current = false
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
    startingRef.current = true
    const generation = generationRef.current
    let stream
    try {
      const socket = await connect()
      if (generation !== generationRef.current) return
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (generation !== generationRef.current || socket.readyState !== WebSocket.OPEN) {
        stream.getTracks().forEach(track => track.stop())
        return
      }
      streamRef.current = stream
      stopPlayback()
      const recorder = new MediaRecorder(stream)
      const chunks = []
      recorderRef.current = recorder
      recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data) }
      recorder.onstop = async () => {
        clearInterval(recordTimerRef.current)
        stream.getTracks().forEach(track => track.stop())
        streamRef.current = null
        recorderRef.current = null
        setRecording(false)
        setStatus('ready')
        const blob = new Blob(chunks, { type: recorder.mimeType })
        if (blob.size < 2000) { notify.info('That was a little short. Try speaking for a few seconds.'); return }
        beginTurn('transcribing')
        try {
          const data = await blob.arrayBuffer()
          if (generation !== generationRef.current) return
          socket.send(data)
        } catch { fail('Your recording could not be sent. Please try again.') }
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
      setError(recordError.name === 'NotAllowedError'
        ? 'Allow microphone access in your browser, then try again. You can also type below.'
        : recordError.name === 'NotFoundError' ? 'No microphone was found. Connect one or type below.'
          : 'Could not start recording. Check your microphone and backend connection.')
      setStatus('ready')
    } finally {
      if (generation === generationRef.current) startingRef.current = false
    }
  }

  function toggleMuted(value) {
    mutedRef.current = value
    setMuted(value)
    if (value) { stopPlayback(); finishTurn() }
  }

  function replay(item) {
    if (busyRef.current || recorderRef.current || startingRef.current) return
    if (playingId === item.id) { stopPlayback(); return }
    stopPlayback()
    queueRef.current = item.audio.map(url => ({ url, id: item.id }))
    playNext()
  }

  function reset() {
    generationRef.current += 1
    const socket = socketRef.current
    socketRef.current = null
    connectingRef.current = null
    if (socket) {
      socket.onmessage = null
      socket.onerror = null
      socket.close()
    }
    cancelRecording()
    stopPlayback()
    urlsRef.current.forEach(url => URL.revokeObjectURL(url))
    urlsRef.current = []
    audioEndedRef.current = true
    busyRef.current = false
    setMessages([])
    setError('')
    setConnection('disconnected')
    setStatus('ready')
  }

  useEffect(() => () => { reset() }, []) // Release microphone, socket, and audio on unmount.

  return { messages, connection, status, recording, seconds, muted, error, playingId,
    sendText, startRecording, stopRecording, toggleMuted, replay, reset,
    busy: status !== 'ready' && status !== 'listening' }
}
