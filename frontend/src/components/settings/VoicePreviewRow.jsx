import { PauseCircleOutlined, PlayCircleOutlined } from '@ant-design/icons'
import { Button, Input, Space } from 'antd'
import { useState } from 'react'
import { PREVIEW_TEXT, PREVIEW_TEXT_MAX } from '../../features/settings/voices'
import { SettingsRow } from './SettingsGroup'

/** A sentence to hear in the chosen voice. `preview` comes from useVoicePreview. */
export default function VoicePreviewRow({ id, description, preview, voice, voiceName, disabled, size }) {
  const [sample, setSample] = useState(PREVIEW_TEXT)
  const busy = preview.status !== 'idle'
  const text = sample.trim()

  function toggle() {
    if (busy) preview.stop()
    else if (text && !disabled) void preview.play(voice, text)
  }

  return <SettingsRow id={id} label="Preview" description={description} stacked>
    <Space.Compact block size={size}>
      <Input value={sample} onChange={event => setSample(event.target.value)} onPressEnter={event => { event.preventDefault(); toggle() }}
        maxLength={PREVIEW_TEXT_MAX} allowClear placeholder="Type a sentence to preview" aria-label="Preview sentence" />
      <Button icon={preview.status === 'playing' ? <PauseCircleOutlined /> : <PlayCircleOutlined />} loading={preview.status === 'loading'}
        disabled={!text || disabled} onClick={toggle} aria-label={busy ? 'Stop preview' : `Preview ${voiceName} voice`}>
        {busy ? 'Stop' : 'Preview'}
      </Button>
    </Space.Compact>
  </SettingsRow>
}
