import { SoundOutlined } from '@ant-design/icons'
import { App, Button, Tooltip, theme } from 'antd'
import { useState } from 'react'
import { pronounce } from '../../features/vocabulary/pronounce'

export default function PronounceButton({ term }) {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const [busy, setBusy] = useState(false)

  async function speak() {
    setBusy(true)
    try {
      await pronounce(term)
    } catch (error) {
      message.error(error.message || 'Pronunciation is unavailable.')
    } finally {
      setBusy(false)
    }
  }

  return <Tooltip title="Pronounce">
    <Button type="text" size="small" icon={<SoundOutlined />} loading={busy} onClick={() => { void speak() }}
      aria-label={`Pronounce ${term}`} style={{ color: token.colorPrimary }} />
  </Tooltip>
}
