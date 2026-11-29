# Fluentify frontend

A React + Ant Design app with routed dashboard, sessions, and conversation pages, hands-free voice input, automatic streamed voice playback, and replay. Voice replies are always enabled. Sessions and text messages are stored by the backend in PostgreSQL; replay audio remains browser-session-only. Frontend UI conventions are documented in [AGENTS.md](../AGENTS.md).

The main tutor instructions live in [backend/prompt.md](../backend/prompt.md). The LLM service reads this file for every reply, so prompt edits apply to the next request. Responses have no prompt-imposed sentence or word limit; ask for a detailed explanation or story to test longer streamed speech.

## Run

After completing frontend and backend setup, run `./start.sh` from the project
root to start both together. It runs this frontend with `yarn dev`; Ctrl+C stops
both services. See the [project guide](../README.md).

Start the backend and its local Kokoro-FastAPI speech service using the commands in [backend/README.md](../backend/README.md). For local speech, download the Parakeet transcription model (`python scripts/download_parakeet.py`). Then open **Settings** in the app to add an OpenRouter, OpenAI or Anthropic API key and, if you like, switch speech to a cloud provider. The combined launcher waits for speech readiness before starting the backend on port 8000.

Then:

```sh
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173 and create or open an active session. The frontend connects when you send a message or click “Start conversation”. Allow microphone access once, then speak naturally. Silero VAD v5 detects speech in the browser after about 1.2 seconds of silence, followed by the existing 2-second confirmation countdown. Speak again to continue the utterance or use “Cancel send”. During Mira’s voice reply and replay, speech detection pauses so speakers cannot become a user message. After playback drains, detection resumes automatically following a 500 ms echo delay plus reported device output latency. Speak after the status returns to “Listening”; voice interruption during playback is disabled. The microphone mute control affects input only, not voice replies. Click “End conversation” to release the microphone and stop any pending reply. Pause at least once every two minutes; longer uninterrupted speech ends voice capture with a visible message. Enter sends text; Shift + Enter inserts a new line. “New conversation” starts a fresh database-backed conversation and clears the chat only after creation succeeds.

Microphone access needs localhost or HTTPS and browser permission. Voice replies play automatically when the browser permits it; use “Play reply” to listen again or if autoplay is blocked.

To use another backend, put this in `frontend/.env.local`:

```env
VITE_API_URL=http://localhost:8000
```

## Routing and source structure

Routes use React Router's data router. `/` redirects to `/dashboard`; `/sessions` loads recent sessions; `/sessions/:sessionId` opens an existing conversation. Unknown pages and invalid session IDs show a 404 page. Route errors offer a retry while keeping navigation available. Session creation is an explicit button action, never a route loader side effect.

```text
src/
  app/                 Route configuration and shared URL helpers
  layouts/             Shared navigation and route outlet
  pages/               Lazy-loaded route screens and error pages
  components/chat/     Chat presentation and message components
  features/sessions/   Session API, loaders, and creation hook
  features/voice/      Voice hook, protocol, playback, and speech detection
  lib/                 Shared HTTP client and backend URL
```

Add future routes to `src/app/router.jsx`, URLs to `src/app/paths.js`, and page components to `src/pages/`. Keep feature behavior under `src/features/` and reusable presentation under `src/components/`; no global state library is needed for this structure.

Navigating away releases microphones, sockets, playback, and pending requests without completing the database session. New conversation explicitly resets the old session after successful creation. Sending a message or starting voice connects and restores the backend's bounded recent history. Existing messages are not duplicated on reconnect. Audio replay cannot survive a page reload because audio is not stored by the backend. The existing voice handshake validates database existence/status; malformed route IDs are rejected immediately. Completed-session transcript browsing is not implemented by the existing API/UI. Dashboard metrics remain explicitly labelled demo data.

### Production hosting

Run `npm run build` and serve `dist/`. With browser-history routing, the production host must fall back to `index.html` for frontend routes such as `/sessions/<uuid>`; do not rewrite API requests or missing static assets. Vite dev/preview already provide SPA fallback. For a subdirectory deployment, configure both Vite's `base` and the router's `basename`; the default deployment is at `/`.

Run `npm audit` before a public deployment. Verification found 8 advisories (2 moderate, 6 high) in the existing build-tool dependency chains, including Tailwind and the static-copy plugin. Suggested forced fixes include breaking upgrades/downgrades; these are not applied as part of a routing refactor. The build also reports a large shared dependency chunk, although page and speech-model loading are split on demand.

## API contract

The WebSocket at `/api/voice/ws` uses protocol version 1. The frontend sends `session.start` and waits for `session.ready` before submitting `user.text` or `capture.start` plus a framed recording. Binary frames contain a 38-byte header as documented in `backend/app/lib/protocol.py`; replies contain raw mono signed 16-bit little-endian PCM at the sample rate announced in `audio.start`, not WAV chunks.

Assistant text arrives in `assistant.text.delta` events. Audio is played continuously with scheduled Web Audio buffers. Text becomes visible when playback starts; this is onset synchronization, not word alignment. A completed reply is wrapped into one WAV for replay. `audio.end` means generation finished; the UI waits for playback to drain before returning to ready. Provider and connection errors remain visible.

Kokoro-FastAPI accepts text per HTTP request and streams the response audio. The backend progressively submits complete phrases while OpenRouter streams the LLM reply, with a deadline for flushing safe word boundaries during text pauses. It does not use a bidirectional provider TTS WebSocket. Transcription remains batch-based: each VAD utterance is sent as a complete mono 16 kHz WAV. The microphone is continuous in the browser; STT does not stream partial transcripts.

```sh
npm run lint
npm test
npm run build
```

## Voice detection and interruption

`src/features/voice/voiceDetector.js` lazy-loads `@ricky0123/vad-web` and ONNX Runtime when a voice conversation starts. Vite serves and copies the Silero v5 model, worklet, and matching WASM/MJS files under `/vad/`; there is no runtime CDN dependency. WASM uses one thread and does not require cross-origin isolation. This local model detects speech only; speech synthesis uses Kokoro-FastAPI.

Detection uses speech probability thresholds of 0.5/0.35, 400 ms of confirmed speech, 300 ms of leading audio, and 1,200 ms of silence before submitting. Short detections are discarded. These values are in `voiceDetector.js` and can be tuned for your microphone and speaking pace. Echo cancellation, noise suppression, and automatic gain control are requested from the browser. VAD cannot identify the speaker or decide whether a thought is complete. Browser echo cancellation alone is insufficient to prevent speaker feedback, so playback suppression is enforced even if echo cancellation is available.

While playback is idle, the client sends `input.cancel` as soon as speech is confirmed, cancelling the backend response or pending transcription before audio starts. During playback, all speech callbacks are ignored and the detector pauses without stopping the microphone tracks. Pausing drains in-flight inference and discards the speech segment, pre-roll, and model state. Resume uses the same microphone stream; end/reset/destroy stop its tracks. The playback gate starts before the first PCM source is scheduled, stays closed through streaming gaps until actual playback ends, and also covers replay, stop, and playback errors. A new playback invalidates an older resume timer. This is turn-taking voice chat; simultaneous voice interruption requires stronger echo handling before it can be enabled safely. `capture_id` on transcripts/status and `input_id` on `turn.started` prevent old output from taking over a new utterance. The backend keeps its receive loop responsive during batch STT, discards cancelled results, and keeps only the latest pending utterance while a native transcription finishes. A running native transcription cannot be physically aborted. `session.ping` every 15 seconds keeps an idle listening conversation connected. End, reset, disconnect, and component cleanup invalidate callbacks and release microphone resources.

Automated tests cover VAD turn submission, noise misfires, silence timing, cancellation before playback, rejection of speaker echo during playback/gaps/echo tails/replay, stale output, microphone permission errors, and cleanup. A live microphone/speaker check is still needed to tune echo handling for the target browser and hardware.
