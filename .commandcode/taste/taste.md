# Taste

## Workflow
- Wants the agent to focus on writing code and avoid installing dependencies or downloading models/runtimes; prefers to run installs and model downloads himself rather than have the agent do them. Confidence: 0.8
- Wants env/config files scaffolded proactively with placeholder values (e.g. a dummy `LLM_API_KEY`), so he fills in real secrets/keys himself. Confidence: 0.6

## Architecture & Tooling
- Prefers fully local, self-hosted, offline-capable stacks for personal / local projects over managed cloud infrastructure (e.g. opting to drop LiveKit and run local Whisper STT + Kokoro TTS instead). Confidence: 0.6
- Prefers keeping the LLM layer pluggable/swappable rather than locked to one provider. Confidence: 0.5
