import { AudioOutlined, KeyOutlined, RobotOutlined, UserOutlined } from '@ant-design/icons'
import { Alert, App, Button, Card, Flex, Grid, Menu, Segmented, Skeleton, theme } from 'antd'
import { useSearchParams } from 'react-router'
import PageHeader from '../components/overview/PageHeader'
import ApiKeysSection from '../components/settings/ApiKeysSection'
import ModelsSection from '../components/settings/ModelsSection'
import ProfileSection from '../components/settings/ProfileSection'
import SpeechSection from '../components/settings/SpeechSection'
import { missingKeys, providerName, settingsSection } from '../features/settings/aiSettings'
import { useAiSettings } from '../features/settings/useAiSettings'

const SECTIONS = [
  { key: 'profile', label: 'Profile & learning', short: 'Profile', icon: <UserOutlined />, description: 'Who you are and how you like to practise.' },
  { key: 'keys', label: 'API keys', short: 'Keys', icon: <KeyOutlined />, description: 'Connect the AI providers you want to use.' },
  { key: 'models', label: 'AI model', short: 'Model', icon: <RobotOutlined />, description: 'Choose what thinks and writes for your tutor.' },
  { key: 'speech', label: 'Voice & speech', short: 'Voice', icon: <AudioOutlined />, description: 'Choose how your tutor listens and speaks.' },
]

/** Sections that depend on the backend's AI settings share its loading and error states. */
function AiSection({ section, ai, mobile, size, onOpenKeys }) {
  const { message } = App.useApp()
  if (!ai.settings) {
    return ai.loading
      ? <Card><Skeleton active aria-label="Loading AI settings" /></Card>
      : <Alert type="error" showIcon title={ai.error ?? 'AI settings could not be loaded.'} action={<Button size="small" onClick={ai.retry}>Retry</Button>} />
  }
  if (section === 'keys') return <ApiKeysSection ai={ai} size={size} />
  const save = changes => { ai.update(changes).catch(error => message.error(error.message)) }
  const Section = section === 'models' ? ModelsSection : SpeechSection
  return <Section ai={ai} save={save} mobile={mobile} size={size} onOpenKeys={onOpenKeys} />
}

export default function SettingsPage() {
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  const mobile = screens.sm === false
  // The section menu moves above the content when there is no room beside it.
  const stacked = screens.md === false
  const size = mobile ? 'large' : 'middle'
  const [params, setParams] = useSearchParams()
  const selected = settingsSection(params.get('section'))
  const section = SECTIONS.find(item => item.key === selected)
  const ai = useAiSettings()
  const open = key => setParams(key === 'profile' ? {} : { section: key }, { replace: true })
  const missing = ai.settings ? missingKeys(ai.settings) : []

  return <Flex vertical className="page-content overview-page settings-page">
    <Flex vertical gap={token.marginLG} className="settings-layout">
      <PageHeader title="Settings" description={section.description} />
      <div className="settings-shell">
        <nav aria-label="Settings sections" className="settings-nav">
          {stacked
            ? <Segmented block value={selected} onChange={open} size={size}
              options={SECTIONS.map(item => ({ value: item.key, label: item.short }))} />
            : <Card styles={{ body: { padding: token.paddingXXS } }}>
              <Menu mode="inline" selectedKeys={[selected]} onClick={({ key }) => open(key)} className="settings-menu"
                items={SECTIONS.map(({ key, label, icon }) => ({ key, label, icon }))} style={{ borderInlineEnd: 0 }} />
            </Card>}
        </nav>
        <Flex vertical gap="middle" className="settings-content">
          {missing.length > 0 && <Alert type="warning" showIcon
            title={`Add your ${missing.map(providerName).join(' and ')} API key`}
            description="The app is set to use this provider, so its features won’t work until the key is saved."
            action={selected !== 'keys' && <Button size="small" type="primary" onClick={() => open('keys')}>Add key</Button>} />}
          {selected === 'profile'
            ? <ProfileSection mobile={mobile} />
            : <AiSection section={selected} ai={ai} mobile={mobile} size={size} onOpenKeys={() => open('keys')} />}
        </Flex>
      </div>
    </Flex>
  </Flex>
}
