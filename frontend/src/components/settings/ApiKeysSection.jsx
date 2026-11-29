import { ExportOutlined } from '@ant-design/icons'
import { Alert, App, Button, Flex, Input, Popconfirm, Space, Tag, Typography, theme } from 'antd'
import { useState } from 'react'
import { API_KEY_PROVIDERS } from '../../features/settings/aiSettings'
import Caption from '../Caption'
import { SettingsGroup } from './SettingsGroup'

/** One provider's key. A saved key is shown only as its last characters; pasting a new one replaces it. */
function ApiKeyRow({ provider, status, ai, size }) {
  const { token } = theme.useToken()
  const { message } = App.useApp()
  const [value, setValue] = useState('')
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  const configured = Boolean(status?.configured)

  async function run(action, operation) {
    setBusy(action)
    setError(null)
    try {
      return await operation()
    } catch (failure) {
      setError(failure.message)
      return null
    } finally {
      setBusy(null)
    }
  }

  async function save() {
    if (!value.trim() || busy) return
    const settings = await run('save', () => ai.saveKey(provider.id, value))
    if (!settings) return
    setValue('')
    if (settings.keyVerified) message.success(`${provider.name} key saved and checked`)
    else message.warning(`${provider.name} key saved, but it could not be checked right now`)
  }

  async function remove() {
    if (await run('remove', () => ai.removeKey(provider.id))) message.success(`${provider.name} key removed`)
  }

  return <Flex vertical gap={token.marginXS} style={{ padding: `${token.paddingSM}px ${token.padding}px` }}>
    <Flex justify="space-between" align="flex-start" gap="small" wrap>
      <Flex vertical className="settings-row-copy">
        <Typography.Text id={`key-${provider.id}`} strong>{provider.name}</Typography.Text>
        <Caption>{provider.description}</Caption>
      </Flex>
      <Tag color={configured ? 'success' : 'default'}>{configured ? `Saved ${status.hint}` : 'Not added'}</Tag>
    </Flex>
    <Space.Compact block size={size}>
      <Input.Password value={value} onChange={event => { setValue(event.target.value); setError(null) }} onPressEnter={() => { void save() }}
        placeholder={configured ? 'Paste a new key to replace it' : `Paste your key (${provider.placeholder})`}
        autoComplete="off" spellCheck={false} aria-labelledby={`key-${provider.id}`} maxLength={400} />
      <Button type="primary" loading={busy === 'save'} disabled={!value.trim() || Boolean(busy)} onClick={() => { void save() }} aria-label={`Save ${provider.name} key`}>
        Save
      </Button>
    </Space.Compact>
    <Flex justify="space-between" align="center" gap="small" wrap>
      <Typography.Link href={provider.url} target="_blank" rel="noreferrer" style={{ fontSize: token.fontSizeSM }}>
        Get a key <ExportOutlined />
      </Typography.Link>
      {configured && <Popconfirm title={`Remove the ${provider.name} key?`} description="Features that use it stop until you add a key again."
        okText="Remove" okButtonProps={{ danger: true }} onConfirm={remove}>
        <Button size="small" danger loading={busy === 'remove'} disabled={Boolean(busy)}>Remove</Button>
      </Popconfirm>}
    </Flex>
    {error && <Alert type="error" showIcon title={error} />}
  </Flex>
}

export default function ApiKeysSection({ ai, size }) {
  return <Flex vertical gap="middle">
    <SettingsGroup id="settings-api-keys" title="API keys">
      {API_KEY_PROVIDERS.map(provider => <ApiKeyRow key={provider.id} provider={provider} status={ai.settings.keys[provider.id]} ai={ai} size={size} />)}
    </SettingsGroup>
    <Caption>
      Keys are saved on the computer running the backend, in a file only your user account can read. They are never sent back to this browser,
      and each one is sent only to its own provider. Anyone who can reach your backend can use them, so keep it private.
    </Caption>
  </Flex>
}
