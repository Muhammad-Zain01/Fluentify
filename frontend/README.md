# Fluent — English conversation POC

A minimal React + Ant Design chat with text messages, microphone recording, reply status, automatic streamed voice playback, and replay. Voice replies are always enabled. Conversation history is kept only for the current session. Frontend UI conventions are documented in [AGENTS.md](../AGENTS.md).

## Run

Start the existing backend on port 8000 (with its voice models and LLM configuration ready), then:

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

One WebSocket at `/api/voice/ws` accepts recorded audio as binary or text as `{"type":"text","text":"Hello"}`. The backend sends `status`, `transcript` (voice only), `reply`, `audio` metadata followed by binary WAV chunks, and `audio_end`. `empty` and `error` events are shown to the user. Text replies arrive as a complete message; audio arrives and plays in chunks. No simulated token streaming.

```sh
npm run lint
npm run build
```
