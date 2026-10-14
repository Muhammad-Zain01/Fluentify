import { Alert, Button, Flex, Form, Grid, Input, Segmented, Select, Spin, Typography, theme } from 'antd'
import { useEffect, useRef } from 'react'
import PageHeader from '../components/overview/PageHeader'
import { SettingsGroup, SettingsRow } from '../components/settings/SettingsGroup'
import VoiceSettingsGroup from '../components/settings/VoiceSettingsGroup'
import { DAILY_GOAL_OPTIONS, DIFFICULTY_OPTIONS } from '../features/settings/preferences'
import { useLearnerSettings } from '../features/settings/useLearnerSettings'

const GOAL_CHOICES = DAILY_GOAL_OPTIONS.map(({ value }) => ({ value, label: `${value} min` }))
const LEVEL_CHOICES = DIFFICULTY_OPTIONS.map(({ value, label }) => ({ value, label }))

export default function SettingsPage() {
  const { token } = theme.useToken()
  const mobile = Grid.useBreakpoint().sm === false
  const [form] = Form.useForm()
  const editingName = useRef(false)
  const preferences = useLearnerSettings()
  const difficulty = Form.useWatch('difficulty', form)
  const fullName = Form.useWatch('fullName', form)
  const nameChanged = preferences.settings && typeof fullName === 'string'
    && fullName.trim() !== preferences.settings.fullName

  // Apply committed server values after all queued edits finish, keeping newer typing intact.
  useEffect(() => {
    if (preferences.settings && !preferences.saving) {
      const fields = { ...preferences.settings }
      // Server normalization must not remove a space while the learner is typing their name.
      if (editingName.current) delete fields.fullName
      form.setFieldsValue(fields)
    }
  }, [form, preferences.settings, preferences.saving])

  async function saveName() {
    if (!nameChanged) return
    await preferences.save({ fullName })
  }

  function saveChangedPreferences(changes) {
    const autosaved = Object.fromEntries(Object.entries(changes).filter(([key]) => key !== 'fullName'))
    if (Object.keys(autosaved).length) void preferences.save(autosaved)
  }

  return <Flex vertical className="page-content overview-page settings-page">
    <Flex vertical gap={token.marginXL} className="settings-layout">
      <PageHeader title="Settings" description="Save your name when you’re ready. Other learning preferences save automatically." />
      <Form form={form} onValuesChange={saveChangedPreferences} size={mobile ? 'large' : 'middle'} aria-label="Settings">
        <Flex vertical gap={token.marginLG}>
          {preferences.error && <Alert type="error" showIcon title={preferences.error}
            action={<Button size="small" onClick={preferences.retry} loading={preferences.loading}>Retry</Button>} />}
          {(preferences.loading || preferences.saving) && <Flex align="center" gap="small" role="status">
            <Spin size="small" /><Typography.Text type="secondary">{preferences.saving ? 'Saving settings…' : 'Loading settings…'}</Typography.Text>
          </Flex>}
          <SettingsGroup id="settings-profile" title="Profile">
            <SettingsRow key="name" id="setting-name" label="Name" description="How the tutor addresses you.">
              <Flex gap="small" className="settings-name">
                <Form.Item name="fullName" noStyle>
                  <Input disabled={!preferences.settings} maxLength={60} placeholder="Your name" autoComplete="name" aria-labelledby="setting-name" className="settings-field"
                    onFocus={() => { editingName.current = true }} onBlur={() => { editingName.current = false }} onPressEnter={() => { void saveName() }} />
                </Form.Item>
                <Button type="primary" loading={preferences.saving} disabled={!nameChanged || !preferences.settings} onClick={() => { void saveName() }} aria-label="Save name">
                  Save
                </Button>
              </Flex>
            </SettingsRow>
          </SettingsGroup>

          <SettingsGroup id="settings-learning" title="Learning">
            <SettingsRow key="goal" id="setting-goal" label="Daily goal" description="Practice time you aim for each day.">
              <Form.Item name="dailyGoal" noStyle>
                <Select disabled={!preferences.settings} options={GOAL_CHOICES} aria-labelledby="setting-goal" className="settings-field-narrow" />
              </Form.Item>
            </SettingsRow>
            <SettingsRow key="level" id="setting-level" label="Level" description={DIFFICULTY_OPTIONS.find(option => option.value === difficulty)?.description}>
              <Form.Item name="difficulty" noStyle>
                <Segmented disabled={!preferences.settings} options={LEVEL_CHOICES} block={mobile} vertical={mobile} aria-labelledby="setting-level" />
              </Form.Item>
            </SettingsRow>
          </SettingsGroup>

          <VoiceSettingsGroup size={mobile ? 'large' : 'middle'} />
        </Flex>
      </Form>
    </Flex>
  </Flex>
}
