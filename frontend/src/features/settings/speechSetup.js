// What each speech option needs before it works. Commands run in the backend folder unless noted.
import { SPEECH_PROVIDER_IDS, providerName } from './aiSettings.js'

const step = (label, done, extra = {}) => ({ label, done, ...extra })

function localTranscription(local) {
  const steps = [
    step('A Mac with Apple Silicon', local.appleSilicon),
    step('Backend packages installed', local.parakeetPackage, { command: '.venv/bin/python -m pip install -r requirements.txt' }),
    step('Parakeet model downloaded (about 3 GB of disk space)', local.parakeetModel, { command: '.venv/bin/python scripts/download_parakeet.py' }),
  ]
  const ready = steps.every(item => item.done)
  return {
    state: ready ? 'ready' : local.appleSilicon ? 'setup' : 'unsupported',
    steps,
    note: 'Free, private and works offline once installed. No API key needed.',
  }
}

function localVoice(local) {
  // A running service proves everything else, however it was installed.
  const installed = local.kokoroInstalled || local.kokoroRunning
  return {
    state: local.kokoroRunning ? 'ready' : 'setup',
    steps: [
      // The app can't check these tools, so they only count once Kokoro is installed.
      step('Git and uv on this computer (on a Mac, install uv with Homebrew)', installed ? true : null, { command: 'brew install uv' }),
      step('Kokoro installed (about 1.3 GB of disk space)', installed, { command: '.venv/bin/python scripts/kokoro_service.py setup' }),
      step('Speech service running. Restart the app from the project’s main folder', local.kokoroRunning, { command: './start.sh' }),
    ],
    note: 'Free and private. No API key needed. Docker also works; see the backend guide.',
  }
}

function cloud(job, id, keys) {
  const configured = Boolean(keys?.[id]?.configured)
  const sent = job === 'stt' ? 'Your recordings are' : 'The tutor’s reply text is'
  return {
    state: configured ? 'ready' : 'setup',
    steps: [
      step(`${providerName(id)} API key saved`, configured, { addKey: !configured }),
      step(`An internet connection and credit in your ${providerName(id)} account`, null),
    ],
    note: `Nothing to download. ${sent} sent to ${providerName(id)}, and your account is billed.`,
  }
}

/** One entry per provider for a job: 'stt' (listening) or 'tts' (the tutor's voice). */
export function speechOptions(job, { keys, local }) {
  return SPEECH_PROVIDER_IDS.map(id => {
    const base = { id, name: providerName(id) }
    if (id !== 'local') return { ...base, ...cloud(job, id, keys) }
    if (!local) return { ...base, state: 'unknown', steps: [], note: 'Checking what is installed on this computer…' }
    return { ...base, ...(job === 'stt' ? localTranscription(local) : localVoice(local)) }
  })
}

export const SETUP_STATES = {
  ready: { label: 'Ready', color: 'success' },
  setup: { label: 'Needs setup', color: 'warning' },
  unsupported: { label: 'Not supported here', color: 'default' },
  unknown: { label: 'Not checked', color: 'default' },
}
