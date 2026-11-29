import { PauseCircleOutlined, PlayCircleOutlined } from '@ant-design/icons'
import { Alert, Button, Input, Select, Space } from 'antd'
import { useCallback, useState } from 'react'
import { fetchCloudVoicePreview } from '../../features/settings/aiApi'
import { cloudVoiceLabel } from '../../features/settings/aiSettings'
import { useVoicePreview } from '../../features/settings/useVoicePreview'
import { PREVIEW_TEXT, PREVIEW_TEXT_MAX } from '../../features/settings/voices'
import { SettingsRow, SettingsGroup } from './SettingsGroup'

/** The voice of the chosen cloud speech model, with a spoken preview. */
export default function CloudVoiceGroup({ preferences, voices, loading, disabled, save, size }) {
  const { ttsProvider: provider, ttsModel: model, ttsVoice: voice } = preferences
  const fetchPreview = useCallback(options => fetchCloudVoicePreview({ ...options, provider, model }), [provider, model])
  const preview = useVoicePreview(fetchPreview)
  const [sample, setSample] = useState(PREVIEW_TEXT)
  const busy = preview.status !== 'idle'
  const text = sample.trim()
  const options = (voices.includes(voice) ? voices : [voice, ...voices]).map(id => ({ value: id, label: cloudVoiceLabel(id) }))

  function togglePreview() {
    if (busy) preview.stop()
    else if (text) void preview.play(voice, text)
  }

  return <SettingsGroup id="settings-cloud-voice" title="Tutor voice">
    <SettingsRow key="voice" id="setting-cloud-voice" label="Voice" description="Your tutor speaks every reply in this voice.">
      <Select showSearch value={voice} options={options} loading={loading} disabled={disabled} size={size} className="settings-model-field"
        popupMatchSelectWidth={360} aria-labelledby="setting-cloud-voice" onChange={ttsVoice => { preview.stop(); save({ ttsVoice }) }} />
    </SettingsRow>
    <SettingsRow key="preview" id="setting-cloud-preview" label="Preview" description="Each preview is billed to your account, like any spoken reply." stacked>
      <Space.Compact block size={size}>
        <Input value={sample} onChange={event => setSample(event.target.value)} onPressEnter={togglePreview}
          maxLength={PREVIEW_TEXT_MAX} allowClear placeholder="Type a sentence to preview" aria-label="Preview sentence" />
        <Button icon={preview.status === 'playing' ? <PauseCircleOutlined /> : <PlayCircleOutlined />} loading={preview.status === 'loading'}
          disabled={!text || disabled} onClick={togglePreview}>
          {busy ? 'Stop' : 'Preview'}
        </Button>
      </Space.Compact>
    </SettingsRow>
    {preview.error && <Alert key="preview-error" banner type="error" title={preview.error} closable={{ onClose: preview.clearError }} />}
  </SettingsGroup>
}
