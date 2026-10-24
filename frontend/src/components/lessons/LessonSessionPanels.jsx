import { BulbOutlined, CheckCircleFilled, ClockCircleOutlined, FlagOutlined, QuestionCircleOutlined, TeamOutlined, TrophyOutlined } from '@ant-design/icons'
import { App as AntApp, Alert, Avatar, Button, Card, Flex, Progress, Result, Steps, Tag, Typography, theme } from 'antd'
import { useEffect, useRef } from 'react'
import { useNavigate } from 'react-router'
import { paths } from '../../app/paths'
import { leaveAttempt } from '../../features/lessons/api'
import { lessonTiming, unhelpedLessonTask } from '../../features/lessons/presentation'
import { formatActiveTime } from '../../features/voice/activeTime'
import { semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'
import MistakeExample from '../MistakeExample'
import { ScenarioCard } from './LessonDetailDrawer'
import LessonVocabulary from './LessonVocabulary'

const panelStyles = { header: { borderBottom: 0, minHeight: 44 }, body: { paddingTop: 0 } }

function PanelTitle({ icon, tone = 'primary', children }) {
  const { token } = theme.useToken()
  return <Flex align="center" gap={token.marginXS}>
    <Avatar size={token.controlHeightSM} icon={icon} style={{ ...semanticTone(token, tone), flexShrink: 0 }} aria-hidden="true" />
    <Typography.Text strong>{children}</Typography.Text>
  </Flex>
}

function GoalProgress({ lesson, state, started }) {
  const { token } = theme.useToken()
  const met = state.criteria.filter(item => item.done).length
  const label = state.complete ? 'Complete' : started ? 'In progress' : 'Not started'
  return <Card styles={{ body: { padding: token.padding } }}>
    <Flex vertical gap={token.marginSM}>
      <Flex align="center" justify="space-between" gap="small">
        <PanelTitle icon={<FlagOutlined />} tone={state.complete ? 'success' : 'primary'}>{state.kind === 'review' ? 'Review goal' : 'Lesson goal'}</PanelTitle>
        <Tag color={state.complete ? 'success' : started ? 'processing' : 'default'}>{label}</Tag>
      </Flex>
      <Typography.Text type="secondary">{lesson.goal}</Typography.Text>
      <Flex align="baseline" justify="space-between" gap="small">
        <Typography.Text strong style={{ fontSize: token.fontSizeHeading2, lineHeight: 1, fontVariantNumeric: 'tabular-nums' }}>{state.percent}%</Typography.Text>
        <Caption>{met} of {state.criteria.length} goals met</Caption>
      </Flex>
      <Progress percent={state.percent} showInfo={false} size={{ height: 8 }} strokeColor={state.complete ? token.colorSuccess : token.colorPrimary}
        railColor={token.colorFillSecondary} aria-label={`Lesson ${state.percent}% complete`} style={{ margin: 0 }} />
      <Steps size="small" orientation="vertical" current={state.complete ? state.phase.count : state.phase.index}
        items={state.phase.steps.map((title, index) => ({ title, content: index === state.phase.index && !state.complete && state.trigger_label ? `Questions about ${state.trigger_label}` : undefined }))} />
    </Flex>
  </Card>
}

function LessonClock({ minutes, seconds, live }) {
  const { token } = theme.useToken()
  const timing = lessonTiming(minutes, seconds)
  return <Card styles={{ body: { padding: token.padding } }}>
    <Flex vertical gap={token.marginSM}>
      <Flex align="center" justify="space-between" gap="small">
        <PanelTitle icon={<ClockCircleOutlined />} tone={live ? 'success' : 'primary'}>Lesson time</PanelTitle>
        <Tag color={live ? 'success' : 'default'}>{live ? 'Running' : 'Paused'}</Tag>
      </Flex>
      <Flex align="baseline" justify="space-between" gap="small">
        <Typography.Text strong role="timer" aria-label={`Lesson time ${formatActiveTime(seconds)} of about ${minutes} minutes`}
          style={{ fontSize: token.fontSizeHeading2, lineHeight: 1, fontVariantNumeric: 'tabular-nums' }}>
          {formatActiveTime(seconds)}<Typography.Text type="secondary" style={{ fontSize: token.fontSize, fontWeight: 400 }}> / ~{minutes}:00</Typography.Text>
        </Typography.Text>
        <Caption>{timing.over ? 'Over the usual time — no rush' : seconds ? `About ${timing.remainingMinutes} min left` : `Usually ${minutes} min`}</Caption>
      </Flex>
      <Progress percent={timing.percent} showInfo={false} size={{ height: 6 }} strokeColor={timing.over ? token.colorWarning : token.colorPrimary}
        railColor={token.colorFillSecondary} aria-label={`${Math.round(timing.percent)}% of the usual lesson time`} style={{ margin: 0 }} />
      <Caption>Counts your active practice time, like every session.</Caption>
    </Flex>
  </Card>
}

function CriterionRow({ criterion, index }) {
  const { token } = theme.useToken()
  const color = criterion.done ? token.colorSuccess : token.colorPrimary
  const percentLike = criterion.id === 'accuracy'
  const steps = !percentLike && criterion.target <= 10
  return <Flex vertical gap={token.marginXS} role="listitem" aria-label={`${criterion.label}: ${criterion.count} of ${criterion.target}${criterion.done ? ', done' : ''}`}>
    <Flex align="flex-start" gap={token.marginXS}>
      {criterion.done
        ? <CheckCircleFilled style={{ color: token.colorSuccess, fontSize: token.fontSizeLG, marginTop: 2 }} aria-hidden="true" />
        : <Avatar size={token.fontSizeLG + 2} style={{ fontSize: token.fontSizeSM - 2, flexShrink: 0, color: token.colorTextSecondary, background: token.colorFillAlter }} aria-hidden="true">{index + 1}</Avatar>}
      <Typography.Text style={{ flex: 1, minWidth: 0, color: criterion.done ? token.colorTextSecondary : undefined }}>{criterion.label}</Typography.Text>
      <Caption strong style={{ fontVariantNumeric: 'tabular-nums', flexShrink: 0 }}>{percentLike ? `${criterion.count}%` : `${criterion.count}/${criterion.target}`}</Caption>
    </Flex>
    <Progress className="performance-steps" steps={steps ? criterion.target : undefined} percent={Math.min(100, (criterion.count / criterion.target) * 100)} showInfo={false}
      size={steps ? [null, 6] : { height: 6 }} strokeColor={color} railColor={token.colorFillSecondary} style={{ margin: 0, paddingInlineStart: token.fontSizeLG + token.marginXS }} />
    {criterion.items && <Flex className="lesson-criterion-items" gap={token.marginXXS} wrap style={{ paddingInlineStart: token.fontSizeLG + token.marginXS }}>
      {criterion.items.map(item => {
        const used = criterion.done_items?.includes(item)
        return <Tag className="lesson-criterion-item" key={item} color={used ? 'success' : undefined} icon={used ? <CheckCircleFilled /> : undefined}>{item}</Tag>
      })}
    </Flex>}
  </Flex>
}

function LessonComplete({ lesson, state, seconds }) {
  const navigate = useNavigate()
  const passed = state.passed !== false
  const accuracy = state.check_accuracy != null ? Math.round(state.check_accuracy * 100) : null
  const details = [
    accuracy != null && `${accuracy}% correct without help`,
    state.baseline != null && `you started at ${Math.round(state.baseline * 100)}%`,
    state.self_repairs > 0 && `${state.self_repairs} ${state.self_repairs === 1 ? 'mistake' : 'mistakes'} fixed yourself`,
  ].filter(Boolean).join(' · ')
  return <Card>
    <Result status={passed ? 'success' : 'info'} icon={passed ? <TrophyOutlined /> : undefined} style={{ padding: 0 }}
      title={state.kind === 'review' ? (passed ? 'Review passed!' : 'Review finished') : 'Lesson complete!'}
      subTitle={<>{passed ? `You met every goal of “${lesson.title}” in ${formatActiveTime(seconds)}.` : 'This one needs another round. It comes back tomorrow.'}
        {details && <><br />{details}</>}<br />{state.kind === 'review' ? 'The next review is spaced further out.' : 'A short review comes back tomorrow, then after 3, 7 and 14 days.'}</>}
      extra={[<Button key="all" type="primary" onClick={() => { void navigate(paths.lessons) }}>Back to lessons</Button>]} />
  </Card>
}

/** Live lesson state from the backend: goal and steps, the clock, the criteria, the open clue and the rule. */
export default function LessonSessionPanels({ lesson, sessionId, chat, state }) {
  const { token } = theme.useToken()
  const { message, modal } = AntApp.useApp()
  const navigate = useNavigate()
  const started = chat.messages.some(item => item.role === 'user')
  const announced = useRef(state.complete)
  const unhelped = unhelpedLessonTask(state, lesson)

  useEffect(() => {
    if (state.complete && !announced.current) {
      announced.current = true
      message.success(state.passed === false ? 'Lesson finished — it comes back tomorrow for another round.' : 'Lesson complete — every goal met!')
    }
  }, [state.complete, state.passed, message])

  function endLesson() {
    if (state.complete) return navigate(paths.lessons)
    modal.confirm({
      title: 'Leave this lesson?',
      content: `Your progress (${state.percent}%) is saved. You can continue it from Lessons.`,
      okText: 'Leave lesson', cancelText: 'Keep practising',
      onOk: async () => {
        if (!started) await leaveAttempt(sessionId).catch(() => {})
        await navigate(paths.lessons)
      },
    })
  }

  return <Flex vertical gap={token.marginSM} className="lesson-panels">
    {state.assessment_status === 'running' && <Alert type="info" showIcon title="Checking your answer…" />}
    {state.assessment_status === 'error' && <Alert type="warning" showIcon title="Answer not counted" description={state.assessment_error} />}
    {state.complete && <LessonComplete lesson={lesson} state={state} seconds={chat.activeSeconds} />}
    {state.check_rounds > 0 && !state.complete && state.check_accuracy != null && <Alert type="info" showIcon
      title={`Final check: ${Math.round(state.check_accuracy * 100)}%`}
      description={`Completion requires the accuracy goal and every vocabulary goal. One more round of practice, then another check.`} />}
    {state.clue && !state.complete && <Alert type="warning" showIcon icon={<QuestionCircleOutlined />}
      title="Fix your sentence" description={<>“{state.clue.sentence}” — try again in your next message. Hint {state.clue.level} of 4.</>} />}
    <GoalProgress lesson={lesson} state={state} started={started} />
    <LessonClock minutes={lesson.minutes} seconds={chat.activeSeconds} live={chat.recording} />
    <Card title={<PanelTitle icon={<CheckCircleFilled />} tone="success">Completion criteria</PanelTitle>} styles={panelStyles}>
      <Flex vertical gap={token.margin} role="list" aria-label="Completion criteria">
        {state.criteria.map((criterion, index) => <CriterionRow key={criterion.id} criterion={criterion} index={index} />)}
      </Flex>
    </Card>
    {lesson.scenario && <Card title={<PanelTitle icon={<TeamOutlined />} tone="warning">The scene</PanelTitle>} styles={panelStyles}>
      <ScenarioCard scenario={lesson.scenario} />
    </Card>}
    {unhelped && lesson.vocabulary?.length > 0 && <Alert type="info" showIcon title="Independent practice" description="Your target words are listed above. Use them in your own sentences; definitions and model sentences return after this task." />}
    {!unhelped && <LessonVocabulary vocabulary={lesson.vocabulary} introduced={state.introduced} defaultOpen />}
    {!unhelped && <Card title={<PanelTitle icon={<BulbOutlined />} tone="warning">The rule</PanelTitle>} styles={panelStyles}>
      <Flex vertical gap={token.marginSM}>
        <Typography.Text type="secondary">{lesson.rule}</Typography.Text>
        {lesson.examples?.map((example, index) => <MistakeExample key={index} {...example} />)}
        {lesson.model_sentences?.map(sentence => <Typography.Text key={sentence}>{sentence}</Typography.Text>)}
      </Flex>
    </Card>}
    <Button block onClick={endLesson}>{state.complete ? 'Back to lessons' : 'Leave lesson'}</Button>
  </Flex>
}
