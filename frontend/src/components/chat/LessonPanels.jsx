import { ClockCircleOutlined } from '@ant-design/icons'
import { Alert, Avatar, Badge, Button, Card, Flex, Progress, Tag, Typography, theme } from 'antd'
import KeyVocabulary from './KeyVocabulary'
import PerformancePanel from './PerformancePanel'
import Caption from '../Caption'
import { semanticTone } from '../../theme/designSystem'
import { formatActiveTime } from '../../features/voice/activeTime'
import { useLearnerSettings } from '../../features/settings/useLearnerSettings'

function durationLabel(seconds) {
  const whole = Math.max(0, Math.floor(seconds))
  const parts = [[Math.floor(whole / 3600), 'hours'], [Math.floor((whole % 3600) / 60), 'minutes'], [whole % 60, 'seconds']]
  return parts.filter(([value], index) => value || index === 2).map(([value, unit]) => `${value} ${unit}`).join(' ')
}

function PracticeTime({ seconds, live }) {
  const { token } = theme.useToken()
  const tone = semanticTone(token, live ? 'success' : 'primary')
  const preferences = useLearnerSettings()
  const goalMinutes = preferences.settings?.dailyGoal
  const goal = goalMinutes ? goalMinutes * 60 : null
  const reached = goal !== null && seconds >= goal
  const left = goal === null ? null : Math.max(1, Math.ceil((goal - seconds) / 60))
  const percent = goal === null ? 0 : Math.min(100, (seconds / goal) * 100)
  return <Card styles={{ body: { padding: token.padding } }}>
    <Flex vertical gap={token.marginSM}>
      <Flex align="center" justify="space-between" gap="small">
        <Flex align="center" gap={token.marginXS}>
          <Avatar size={token.controlHeightSM} icon={<ClockCircleOutlined />} style={{ ...tone, flexShrink: 0 }} aria-hidden="true" />
          <Typography.Text strong>Practice time</Typography.Text>
        </Flex>
        <Tag color={live ? 'success' : 'default'}>
          <Badge status={live ? 'processing' : 'default'} color={live ? token.colorSuccess : undefined} text={<span style={{ color: 'inherit', fontSize: token.fontSizeSM }}>{live ? 'Live' : 'Paused'}</span>} />
        </Tag>
      </Flex>
      <Flex align="baseline" justify="space-between" gap="small">
        <Typography.Text strong role="timer" aria-label={`Active practice time: ${durationLabel(seconds)}`}
          style={{ fontSize: token.fontSizeHeading2, lineHeight: 1, fontVariantNumeric: 'tabular-nums', letterSpacing: '-0.02em' }}>
          {formatActiveTime(seconds)}
        </Typography.Text>
        <Caption>{goal === null ? (preferences.error ? 'Goal unavailable' : 'Loading goal…')
          : reached ? 'Goal reached — nice work!' : `${left} min to your ${goalMinutes} min goal`}</Caption>
      </Flex>
      <Progress percent={percent} showInfo={false} size={{ height: 6 }}
        strokeColor={reached ? token.colorSuccess : token.colorPrimary} railColor={token.colorFillSecondary}
        aria-label={goal === null ? 'Daily practice goal is loading' : `${Math.round(percent)}% of the ${goalMinutes} minute goal`} style={{ margin: 0 }} />
      {preferences.error && <Alert type="warning" showIcon title={preferences.error}
        action={<Button size="small" onClick={preferences.retry} loading={preferences.loading}>Retry</Button>} />}
    </Flex>
  </Card>
}

export default function LessonPanels({ activeSeconds = 0, live = false, performance, messages, suggestions = null,
  onRegenerateVocabulary, vocabularyRegenerating, vocabularyNotice }) {
  const { token } = theme.useToken()
  const panelStyle = { header: { borderBottom: 0, minHeight: token.controlHeightLG }, title: { whiteSpace: 'normal', overflowWrap: 'anywhere' }, body: { paddingTop: 0, paddingBottom: token.paddingSM } }

  return <Flex vertical gap={token.marginSM} className="lesson-panels">
    <PracticeTime seconds={activeSeconds} live={live} />
    <PerformancePanel performance={performance} messages={messages} styles={panelStyle} live={live} />
    <KeyVocabulary styles={panelStyle} suggestions={suggestions} onRegenerate={onRegenerateVocabulary}
      regenerating={vocabularyRegenerating} notice={vocabularyNotice}
      canRegenerate={messages?.some(item => item.role === 'user' && item.text?.trim())} />
  </Flex>
}
