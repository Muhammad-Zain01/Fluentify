import { useEffect, useRef, useState } from 'react'
import { Button } from 'antd'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'
const WS_URL = `${API_URL.replace(/^http/, 'ws')}/api/voice/ws`

const MIN_BLOB_BYTES = 2000

export default function App() {
  const socketRef = useRef(null)
  const recorderRef = useRef(null)
  const chunksRef = useRef([])
  const pressingRef = useRef(false)
  const audioRef = useRef(null)
  const audioUrlRef = useRef(null)

  const [connected, setConnected] = useState(false)
  const [recording, setRecording] = useState(false)
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState('Ready')
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [messages, setMessages] = useState([])

  const appendMessage = (role, text) => {
    setMessages((current) => [...current, { role, text }])
  }

  const stopAudio = () => {
    if (audioRef.current) {
      audioRef.current.pause()
      audioRef.current = null
    }
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current)
      audioUrlRef.current = null
    }
  }

  const handleServerMessage = (event) => {
    if (event.data instanceof ArrayBuffer) {
      stopAudio()
      const url = URL.createObjectURL(new Blob([event.data], { type: 'audio/wav' }))
      const audio = new Audio(url)
      audioRef.current = audio
      audioUrlRef.current = url
      audio.onended = () => {
        stopAudio()
        setBusy(false)
        setStatus('Ready')
      }
      audio.onerror = () => {
        stopAudio()
        setBusy(false)
        setStatus('Ready')
        setError('Could not play the reply audio.')
      }
      audio.play().catch(() => setError('The browser blocked audio playback.'))
      return
    }

    const payload = JSON.parse(event.data)

    if (payload.type === 'status') {
      if (payload.state === 'transcribing') setStatus('Transcribing…')
      else if (payload.state === 'thinking') setStatus('Thinking…')
      else setStatus('Speaking…')
    } else if (payload.type === 'transcript') {
      appendMessage('user', payload.text)
    } else if (payload.type === 'reply') {
      appendMessage('assistant', payload.text)
    } else if (payload.type === 'empty') {
      setNote(payload.message)
      setBusy(false)
      setStatus('Ready')
    } else if (payload.type === 'error') {
      setError(payload.message)
      setBusy(false)
      setStatus('Ready')
    }
  }

  const startRecording = async () => {
    const socket = socketRef.current
    pressingRef.current = true
    if (!socket || socket.readyState !== WebSocket.OPEN || busy || recording) return

    setError('')
    setNote('')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const recorder = new MediaRecorder(stream)
      chunksRef.current = []
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data)
      }
      recorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop())
        setRecording(false)
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || 'audio/webm' })
        chunksRef.current = []
        if (blob.size < MIN_BLOB_BYTES) {
          setNote('Too short — hold the button while you speak.')
          return
        }
        setBusy(true)
        setStatus('Transcribing…')
        try {
          socket.send(await blob.arrayBuffer())
        } catch {
          setBusy(false)
          setStatus('Ready')
          setError('Connection lost before the recording could be sent.')
        }
      }
      recorderRef.current = recorder
      recorder.start()
      if (pressingRef.current) {
        setRecording(true)
        setStatus('Listening…')
      } else {
        recorder.stop()
      }
    } catch (recordError) {
      setRecording(false)
      setError(`Microphone access failed: ${recordError.message}`)
    }
  }

  const stopRecording = () => {
    pressingRef.current = false
    if (recorderRef.current?.state === 'recording') recorderRef.current.stop()
    recorderRef.current = null
  }

  const startConversation = () => {
    if (socketRef.current) return
    setError('')
    setStatus('Connecting…')
    const socket = new WebSocket(WS_URL)
    socket.binaryType = 'arraybuffer'
    socket.onopen = () => {
      setConnected(true)
      setStatus('Ready')
    }
    socket.onmessage = handleServerMessage
    socket.onclose = () => {
      stopAudio()
      socketRef.current = null
      setConnected(false)
      setBusy(false)
      setRecording(false)
      setStatus('Disconnected')
    }
    socket.onerror = () => {
      setError(`Could not reach the backend at ${WS_URL}. Is it running?`)
    }
    socketRef.current = socket
  }

  const endConversation = () => {
    setMessages([])
    setNote('')
    socketRef.current?.close()
  }

  useEffect(
    () => () => {
      socketRef.current?.close()
      if (audioRef.current) audioRef.current.pause()
      if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current)
    },
    [],
  )

  const holdDisabled = !connected || busy
  const holdLabel = recording ? 'Release to send' : busy ? 'Working…' : 'Hold to speak'

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
      <section className="w-full max-w-xl rounded-2xl bg-white p-8 shadow-sm">
        <p className="text-center text-sm font-medium uppercase tracking-widest text-blue-600">
          English Learning App
        </p>
        <h1 className="mt-3 text-center text-3xl font-semibold text-slate-900">
          Speak with your tutor
        </h1>
        <p className="mt-3 text-center text-slate-600">
          Hold the button, say something in English, and release. Your tutor will reply out loud.
        </p>

        {messages.length > 0 && (
          <ul className="mt-6 max-h-80 space-y-3 overflow-y-auto" aria-live="polite">
            {messages.map((message, index) => (
              <li
                key={index}
                className={message.role === 'user' ? 'flex justify-end' : 'flex justify-start'}
              >
                <span
                  className={
                    message.role === 'user'
                      ? 'inline-block max-w-[85%] rounded-2xl bg-blue-600 px-4 py-2 text-left text-white'
                      : 'inline-block max-w-[85%] rounded-2xl bg-slate-100 px-4 py-2 text-left text-slate-800'
                  }
                >
                  {message.text}
                </span>
              </li>
            ))}
          </ul>
        )}

        <p className="mt-6 text-center text-sm text-slate-500" aria-live="polite">
          {status}
        </p>
        {note && <p className="mt-2 text-center text-sm text-amber-600">{note}</p>}
        {error && (
          <p className="mt-3 text-center text-sm text-red-600" role="alert">
            {error}
          </p>
        )}

        <div className="mt-8 flex flex-col items-center gap-3">
          {connected ? (
            <>
              <button
                type="button"
                onPointerDown={(event) => {
                  event.currentTarget.setPointerCapture(event.pointerId)
                  startRecording()
                }}
                onPointerUp={stopRecording}
                onPointerCancel={stopRecording}
                disabled={holdDisabled}
                className={`h-14 w-full rounded-xl text-base font-medium transition ${
                  recording
                    ? 'animate-pulse bg-red-500 text-white'
                    : 'bg-blue-600 text-white hover:bg-blue-700'
                } disabled:cursor-not-allowed disabled:bg-slate-300`}
              >
                {holdLabel}
              </button>
              <Button danger onClick={endConversation}>
                End conversation
              </Button>
            </>
          ) : (
            <Button
              type="primary"
              size="large"
              onClick={startConversation}
              loading={status === 'Connecting…'}
            >
              Start conversation
            </Button>
          )}
        </div>
      </section>
    </main>
  )
}
