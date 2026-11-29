import { ReloadOutlined } from '@ant-design/icons'
import { Alert, Button, Flex, Segmented, Select, theme } from 'antd'
import { SPEECH_PROVIDER_IDS, providerOptions, startingVoice } from '../../features/settings/aiSettings'
import { speechOptions } from '../../features/settings/speechSetup'
import { useLocalSetup } from '../../features/settings/useLocalSetup'
import { useProviderModels } from '../../features/settings/useProviderModels'
import Caption from '../Caption'
import CloudVoiceGroup from './CloudVoiceGroup'
import ModelField from './ModelField'
import { SettingsGroup, SettingsRow } from './SettingsGroup'
import SetupGuide from './SetupGuide'
import VoiceSettingsGroup from './VoiceSettingsGroup'

/** Speech in both directions: transcribing the learner, and the tutor's voice. */
export default function SpeechSection({ ai, save, mobile, size, onOpenKeys }) {
  const { token } = theme.useToken()
  const { preferences, keys, openaiSpeechShutdown } = ai.settings
  const { local, checking, error: localError, recheck } = useLocalSetup()
  const { sttProvider, ttsProvider, ttsModel } = preferences
  const transcribers = useProviderModels(sttProvider, 'stt', keys[sttProvider]?.hint ?? '')
  const speakers = useProviderModels(ttsProvider, 'tts', keys[ttsProvider]?.hint ?? '')
  const voices = speakers.models.find(model => model.id === ttsModel)?.voices ?? []
  const modelOptions = (speakers.models.some(model => model.id === ttsModel) ? speakers.models : [{ id: ttsModel }, ...speakers.models])
    .map(model => ({ value: model.id, label: model.id }))
  const shutdown = new Date(`${openaiSpeechShutdown}T00:00:00`).toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' })

  function chooseSpeechModel(model) {
    const ttsVoice = startingVoice(speakers.models.find(option => option.id === model)?.voices ?? [])
    save({ ttsModel: model, ...(ttsVoice ? { ttsVoice } : {}) })
  }

  const providerControl = (id, value, onChange) => <>
    <Segmented block vertical={mobile} value={value} disabled={ai.saving} options={providerOptions(SPEECH_PROVIDER_IDS, keys, value)}
      onChange={onChange} aria-labelledby={id} />
    <Caption>Cloud providers turn on once their key is saved. <Button type="link" size="small" className="settings-inline-link" onClick={onOpenKeys}>Manage API keys</Button></Caption>
  </>

  const guide = (job, selected) => <SetupGuide key="setup" options={speechOptions(job, { keys, local })} selected={selected} onAddKey={onOpenKeys} />

  return <Flex vertical gap={token.marginLG}>
    <Flex justify="space-between" align="center" gap="middle" wrap>
      <Caption className="settings-intro">Listening and speaking are set separately, so you can mix this computer and a cloud provider. Switch at any time; changes apply from your next recording or reply.</Caption>
      <Button size="small" icon={<ReloadOutlined />} loading={checking} onClick={recheck}>Check again</Button>
    </Flex>
    {localError && <Alert type="warning" showIcon title={localError} />}
    <SettingsGroup id="settings-stt" title="Speech to text">
      <SettingsRow key="provider" id="setting-stt-provider" label="Provider" description="Turns what you say into text." stacked>
        {providerControl('setting-stt-provider', sttProvider, provider => save({ sttProvider: provider }))}
      </SettingsRow>
      {sttProvider === 'local'
        ? <SettingsRow key="model" id="setting-stt-model" label="Model" description="The model that runs on this computer.">
          <Caption>Parakeet</Caption>
        </SettingsRow>
        : <SettingsRow key="model" id="setting-stt-model" label="Model" description="Your recordings are sent to this provider.">
          <ModelField value={preferences.sttModel} models={transcribers.models} loading={transcribers.loading} disabled={ai.saving}
            onSave={sttModel => save({ sttModel })} aria-labelledby="setting-stt-model" />
        </SettingsRow>}
      {guide('stt', sttProvider)}
    </SettingsGroup>
    {transcribers.error && <Alert type="warning" showIcon title={transcribers.error} />}

    <SettingsGroup id="settings-tts" title="Text to speech">
      <SettingsRow key="provider" id="setting-tts-provider" label="Provider" description="Gives your tutor a voice." stacked>
        {providerControl('setting-tts-provider', ttsProvider, provider => save({ ttsProvider: provider }))}
      </SettingsRow>
      {ttsProvider === 'local'
        ? <SettingsRow key="model" id="setting-tts-model" label="Model" description="The model that runs on this computer.">
          <Caption>Kokoro</Caption>
        </SettingsRow>
        : <SettingsRow key="model" id="setting-tts-model" label="Model"
          description={ttsProvider === 'openrouter' ? 'Only models with a supported audio format are listed.' : 'OpenAI speech models.'}>
          <Select showSearch value={ttsModel} options={modelOptions} loading={speakers.loading} disabled={ai.saving} className="settings-model-field"
            popupMatchSelectWidth={360} onChange={chooseSpeechModel} aria-labelledby="setting-tts-model" />
        </SettingsRow>}
      {guide('tts', ttsProvider)}
    </SettingsGroup>
    {ttsProvider === 'openai' && <Alert type="warning" showIcon title={`OpenAI turns off these speech models on ${shutdown}`}
      description="OpenAI has not named a replacement that works the same way. Choose This computer or OpenRouter to keep your tutor speaking." />}
    {speakers.error && <Alert type="warning" showIcon title={speakers.error} />}

    {ttsProvider === 'local'
      ? <VoiceSettingsGroup size={size} />
      : <CloudVoiceGroup key={`${ttsProvider}:${ttsModel}`} preferences={preferences} voices={voices} loading={speakers.loading} disabled={ai.saving} save={save} size={size} />}
  </Flex>
}
