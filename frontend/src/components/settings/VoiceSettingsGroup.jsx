import { Alert, App, Button, Flex, Select, theme } from 'antd'
import { useState } from 'react'
import { useVoicePreview } from '../../features/settings/useVoicePreview'
import { useVoiceSettings } from '../../features/settings/useVoiceSettings'
import { VOICE_DESCRIPTIONS, voiceName, voiceOptionGroups } from '../../features/settings/voices'
import Caption from '../Caption'
import { SettingsGroup, SettingsRow } from './SettingsGroup'
import VoicePreviewRow from './VoicePreviewRow'

/** Readable name with a short note on how the voice sounds. */
function VoiceLabel({ name, id }) {
  return <Flex justify="space-between" align="center" gap="small" component="span">
    <span>{name}</span>
    <Caption type="secondary">{VOICE_DESCRIPTIONS[id]}</Caption>
  </Flex>
}

/**
 * Tutor voice picker. Unlike the other settings it is saved explicitly on the
 * backend, so it has its own Save button; previews never change the saved voice.
 */
export default function VoiceSettingsGroup({ size }) {
  const { token } = theme.useToken()
  const { message } = App.useApp()
  const settings = useVoiceSettings()
  const preview = useVoicePreview()
  const [choice, setChoice] = useState(null)
  const selected = choice ?? settings.saved
  const selectedName = settings.voices.find(voice => voice.id === selected)?.name ?? voiceName(selected)
  const dirty = selected !== settings.saved
  function choose(voice) {
    preview.stop()
    preview.clearError()
    settings.clearSaveError()
    setChoice(voice)
  }

  async function save() {
    preview.stop()
    if (await settings.save(selected)) {
      setChoice(null)
      message.success(`Tutor voice set to ${selectedName}`)
    }
  }

  return <SettingsGroup id="settings-tutor-voice" title="Tutor voice">
    {settings.loadError && <Alert key="load" banner type="warning" title={`${settings.loadError} Showing the default voice.`}
      action={<Button size="small" onClick={settings.retry}>Retry</Button>} />}

    <SettingsRow key="voice" id="setting-voice" label="Voice" description={settings.loading ? 'Loading your saved voice…' : `Saved: ${voiceName(settings.saved)}`}>
      <Select value={selected} popupMatchSelectWidth={360} onChange={choose} options={voiceOptionGroups(settings.voices)} size={size}
        loading={settings.loading} disabled={settings.loading || settings.saving} aria-labelledby="setting-voice" className="settings-field"
        labelRender={({ value }) => settings.voices.find(voice => voice.id === value)?.name ?? voiceName(value)}
        optionRender={option => <VoiceLabel id={option.value} name={option.label} />} />
    </SettingsRow>

    <VoicePreviewRow key="preview" id="setting-preview" description="Type a sentence and hear it in the selected voice."
      preview={preview} voice={selected} voiceName={selectedName} disabled={settings.loading} size={size} />

    {preview.error && <Alert key="preview-error" banner type="error" title={preview.error} closable={{ onClose: preview.clearError }} />}
    {settings.saveError && <Alert key="save-error" banner type="error" title={settings.saveError} closable={{ onClose: settings.clearSaveError }} />}

    <Flex key="actions" align="center" justify="space-between" gap="middle" wrap style={{ padding: `${token.paddingSM}px ${token.padding}px` }}>
      <Caption role="status">{dirty ? `${selectedName} isn't saved yet.` : 'Your tutor speaks every reply in this voice.'}</Caption>
      <Flex gap="small">
        {dirty && <Button size={size} onClick={() => choose(null)} disabled={settings.saving}>Cancel</Button>}
        <Button type="primary" size={size} onClick={save} loading={settings.saving} disabled={!dirty || settings.loading} aria-label="Save tutor voice">
          Save
        </Button>
      </Flex>
    </Flex>
  </SettingsGroup>
}
