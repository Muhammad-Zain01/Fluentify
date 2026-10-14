import { App, Flex, Form, Grid, Input, Segmented, Select, theme } from 'antd'
import { useState } from 'react'
import PageHeader from '../components/overview/PageHeader'
import { SettingsGroup, SettingsRow } from '../components/settings/SettingsGroup'
import VoiceSettingsGroup from '../components/settings/VoiceSettingsGroup'
import { DAILY_GOAL_OPTIONS, DIFFICULTY_OPTIONS, loadPreferences, updatePreferences } from '../features/settings/preferences'

const GOAL_CHOICES = DAILY_GOAL_OPTIONS.map(({ value }) => ({ value, label: `${value} min` }))
const LEVEL_CHOICES = DIFFICULTY_OPTIONS.map(({ value, label }) => ({ value, label }))

export default function SettingsPage() {
  const { token } = theme.useToken()
  const { message } = App.useApp()
  const mobile = Grid.useBreakpoint().sm === false
  const [form] = Form.useForm()
  const [initialValues] = useState(loadPreferences)
  const difficulty = Form.useWatch('difficulty', form)

  // Every change is written straight away, so there is nothing to submit or discard.
  // Microphone and speed are chosen in sessions; updating keeps them.
  function persist(_, values) {
    try {
      updatePreferences({ ...values, fullName: values.fullName.trim() })
    } catch {
      message.error({ key: 'settings', content: 'Settings could not be saved in this browser.' })
    }
  }

  return <Flex vertical className="page-content overview-page settings-page">
    <Flex vertical gap={token.marginXL} className="settings-layout">
      <PageHeader title="Settings" description="Changes are saved automatically." />
      <Form form={form} initialValues={initialValues} onValuesChange={persist} size={mobile ? 'large' : 'middle'} aria-label="Settings">
        <Flex vertical gap={token.marginLG}>
          <SettingsGroup id="settings-profile" title="Profile">
            <SettingsRow key="name" id="setting-name" label="Name" description="How the tutor addresses you.">
              <Form.Item name="fullName" noStyle>
                <Input maxLength={60} placeholder="Your name" autoComplete="name" aria-labelledby="setting-name" className="settings-field" />
              </Form.Item>
            </SettingsRow>
          </SettingsGroup>

          <SettingsGroup id="settings-learning" title="Learning">
            <SettingsRow key="goal" id="setting-goal" label="Daily goal" description="Practice time you aim for each day.">
              <Form.Item name="dailyGoal" noStyle>
                <Select options={GOAL_CHOICES} aria-labelledby="setting-goal" className="settings-field-narrow" />
              </Form.Item>
            </SettingsRow>
            <SettingsRow key="level" id="setting-level" label="Level" description={DIFFICULTY_OPTIONS.find(option => option.value === difficulty)?.description}>
              <Form.Item name="difficulty" noStyle>
                <Segmented options={LEVEL_CHOICES} block={mobile} vertical={mobile} aria-labelledby="setting-level" />
              </Form.Item>
            </SettingsRow>
          </SettingsGroup>

          <VoiceSettingsGroup size={mobile ? 'large' : 'middle'} />
        </Flex>
      </Form>
    </Flex>
  </Flex>
}
