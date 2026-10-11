# Fluent — English conversation POC

A minimal React + Ant Design chat with text messages, microphone recording, reply status, automatic streamed voice playback, and replay. Voice replies are always enabled. Conversation history is kept only for the current session. Frontend UI conventions are documented in [AGENTS.md](../AGENTS.md).

The main tutor instructions live in [prompt.md](../prompt.md). The backend reads this file for every reply, so prompt edits apply to the next request. Responses have no prompt-imposed sentence or word limit; ask for a detailed explanation or story to test longer streamed speech.

## Run

Start the existing backend on port 8000 with its Whisper transcription model and OpenRouter key configured. Speech replies use `elevenlabs/eleven-flash-v2.5` with the female `sarah` voice through OpenRouter; no local TTS model is loaded. Configure these with `OPENROUTER_TTS_MODEL` and `OPENROUTER_TTS_VOICE`. `OPENROUTER_API_KEY` defaults to the existing `LLM_API_KEY`.

Then:

```sh
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The frontend connects when you send a message or click “Record”. Click “Send recording” when you finish speaking. Recordings stop automatically after 60 seconds. Enter sends text; Shift + Enter inserts a new line. “New conversation” clears the UI and starts a fresh backend conversation.

Microphone access needs localhost or HTTPS and browser permission. Voice replies play automatically when the browser permits it; use “Play reply” to listen again or if autoplay is blocked.

To use another backend, put this in `frontend/.env.local`:

```env
VITE_API_URL=http://localhost:8000
```

## API contract

The WebSocket at `/api/voice/ws` uses protocol version 1. The frontend sends `session.start` and waits for `session.ready` before submitting `user.text` or `capture.start` plus a framed recording. Binary frames contain a 38-byte header as documented in `backend/app/protocol.py`; replies contain raw mono signed 16-bit little-endian PCM at the negotiated sample rate, not WAV chunks.

Assistant text arrives in `assistant.text.delta` events. Audio is played continuously with scheduled Web Audio buffers. Text becomes visible when playback starts; this is onset synchronization, not word alignment. A completed reply is wrapped into one WAV for replay. `audio.end` means generation finished; the UI waits for playback to drain before returning to ready. Provider and connection errors remain visible.

OpenRouter's speech endpoint accepts fixed text per HTTP request and streams the response audio. The backend submits a short initial segment while the LLM is still streaming, then the remaining text. It does not use a bidirectional provider TTS WebSocket. Recorded microphone input still waits for “Send recording”; continuous live microphone streaming is outside this repair.

```sh
npm run lint
npm test
npm run build
```
