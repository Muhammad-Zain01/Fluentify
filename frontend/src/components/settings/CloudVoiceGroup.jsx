import { Alert, Select } from 'antd'
import { useCallback } from 'react'
import { fetchCloudVoicePreview } from '../../features/settings/aiApi'
import { cloudVoiceLabel } from '../../features/settings/aiSettings'
import { useVoicePreview } from '../../features/settings/useVoicePreview'
import { SettingsGroup, SettingsRow } from './SettingsGroup'
import VoicePreviewRow from './VoicePreviewRow'

/** The voice of the chosen cloud speech model, with a spoken preview. */
export default function CloudVoiceGroup({ preferences, voices, loading, disabled, save, size }) {
  const { ttsProvider: provider, ttsModel: model, ttsVoice: voice } = preferences
  const fetchPreview = useCallback(options => fetchCloudVoicePreview({ ...options, provider, model }), [provider, model])
  const preview = useVoicePreview(fetchPreview)
  const options = (voices.includes(voice) ? voices : [voice, ...voices]).map(id => ({ value: id, label: cloudVoiceLabel(id) }))

  return <SettingsGroup id="settings-cloud-voice" title="Tutor voice">
    <SettingsRow key="voice" id="setting-cloud-voice" label="Voice" description="Your tutor speaks every reply in this voice.">
      <Select showSearch value={voice} options={options} loading={loading} disabled={disabled} size={size} className="settings-model-field"
        popupMatchSelectWidth={360} aria-labelledby="setting-cloud-voice" onChange={ttsVoice => { preview.stop(); save({ ttsVoice }) }} />
    </SettingsRow>
    <VoicePreviewRow key="preview" id="setting-cloud-preview" description="Each preview is billed to your account, like any spoken reply."
      preview={preview} voice={voice} voiceName={cloudVoiceLabel(voice)} disabled={disabled} size={size} />
    {preview.error && <Alert key="preview-error" banner type="error" title={preview.error} closable={{ onClose: preview.clearError }} />}
  </SettingsGroup>
}
