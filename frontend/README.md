# Fluent — English conversation POC

A minimal React + Ant Design chat with text messages, hands-free voice input, reply status, automatic streamed voice playback, and replay. Voice replies are always enabled. Conversation history is kept only for the current session. Frontend UI conventions are documented in [AGENTS.md](../AGENTS.md).

The main tutor instructions live in [backend/prompt.md](../backend/prompt.md). The LLM service reads this file for every reply, so prompt edits apply to the next request. Responses have no prompt-imposed sentence or word limit; ask for a detailed explanation or story to test longer streamed speech.

## Run

Start the backend and its local Kokoro-FastAPI speech service using the commands in [backend/README.md](../backend/README.md). Configure the Whisper transcription model and OpenRouter LLM key in the backend. Speech replies use the local female `af_heart` voice; ElevenLabs is no longer needed. The combined launcher waits for speech readiness before starting the backend on port 8000.

Then:

```sh
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The frontend connects when you send a message or click “Start conversation”. Allow microphone access once, then speak naturally. Silero VAD v5 detects speech in the browser and sends each utterance automatically after about 1.2 seconds of silence. Listening stays active while Mira thinks. During Mira’s voice reply and replay, speech detection pauses so the speakers cannot become a user message. After playback drains, detection resumes automatically following a 500 ms echo delay plus any reported device output latency. Speak after the status returns to “Listening”; voice interruption during playback is disabled. Click “End conversation” to release the microphone and stop any pending reply. Pause at least once every two minutes; longer uninterrupted speech ends voice capture with a visible message. Enter sends text; Shift + Enter inserts a new line. “New conversation” clears the UI and starts a fresh backend conversation.

Microphone access needs localhost or HTTPS and browser permission. Voice replies play automatically when the browser permits it; use “Play reply” to listen again or if autoplay is blocked.

To use another backend, put this in `frontend/.env.local`:

```env
VITE_API_URL=http://localhost:8000
```

## API contract

The WebSocket at `/api/voice/ws` uses protocol version 1. The frontend sends `session.start` and waits for `session.ready` before submitting `user.text` or `capture.start` plus a framed recording. Binary frames contain a 38-byte header as documented in `backend/app/protocol.py`; replies contain raw mono signed 16-bit little-endian PCM at the negotiated sample rate, not WAV chunks.

Assistant text arrives in `assistant.text.delta` events. Audio is played continuously with scheduled Web Audio buffers. Text becomes visible when playback starts; this is onset synchronization, not word alignment. A completed reply is wrapped into one WAV for replay. `audio.end` means generation finished; the UI waits for playback to drain before returning to ready. Provider and connection errors remain visible.

Kokoro-FastAPI accepts text per HTTP request and streams the response audio. The backend progressively submits complete phrases while OpenRouter streams the LLM reply, with a deadline for flushing safe word boundaries during text pauses. It does not use a bidirectional provider TTS WebSocket. Transcription remains batch-based: each VAD utterance is sent as a complete mono 16 kHz WAV. The microphone is continuous in the browser; STT does not stream partial transcripts.

```sh
npm run lint
npm test
npm run build
```

## Voice detection and interruption

`src/voiceDetector.js` lazy-loads `@ricky0123/vad-web` and ONNX Runtime when a voice conversation starts. Vite serves and copies the Silero v5 model, worklet, and matching WASM/MJS files under `/vad/`; there is no runtime CDN dependency. WASM uses one thread and does not require cross-origin isolation. This local model detects speech only; speech synthesis uses Kokoro-FastAPI.

Detection uses speech probability thresholds of 0.5/0.35, 400 ms of confirmed speech, 300 ms of leading audio, and 1,200 ms of silence before submitting. Short detections are discarded. These values are in `voiceDetector.js` and can be tuned for your microphone and speaking pace. Echo cancellation, noise suppression, and automatic gain control are requested from the browser. VAD cannot identify the speaker or decide whether a thought is complete. Browser echo cancellation alone is insufficient to prevent speaker feedback, so playback suppression is enforced even if echo cancellation is available.

While playback is idle, the client sends `input.cancel` as soon as speech is confirmed, cancelling the backend response or pending transcription before audio starts. During playback, all speech callbacks are ignored and the detector pauses without stopping the microphone tracks. Pausing drains in-flight inference and discards the speech segment, pre-roll, and model state. Resume uses the same microphone stream; end/reset/destroy stop its tracks. The playback gate starts before the first PCM source is scheduled, stays closed through streaming gaps until actual playback ends, and also covers replay, stop, and playback errors. A new playback invalidates an older resume timer. This is turn-taking voice chat; simultaneous voice interruption requires stronger echo handling before it can be enabled safely. `capture_id` on transcripts/status and `input_id` on `turn.started` prevent old output from taking over a new utterance. The backend keeps its receive loop responsive during batch STT, discards cancelled results, and keeps only the latest pending utterance while a native transcription finishes. A running native Whisper inference cannot be physically aborted. `session.ping` every 15 seconds keeps an idle listening conversation connected. End, reset, disconnect, and component cleanup invalidate callbacks and release microphone resources.

Automated tests cover VAD turn submission, noise misfires, silence timing, cancellation before playback, rejection of speaker echo during playback/gaps/echo tails/replay, stale output, microphone permission errors, and cleanup. A live microphone/speaker check is still needed to tune echo handling for the target browser and hardware.
