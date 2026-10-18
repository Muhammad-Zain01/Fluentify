import { ArrowLeftOutlined, BulbOutlined, QuestionCircleOutlined, RedoOutlined, RocketOutlined } from '@ant-design/icons'
import { Button, Flex, Progress, Tag, Tooltip, Typography, theme } from 'antd'
import { useLoaderData, useNavigate } from 'react-router'
import { paths } from '../app/paths'
import Caption from '../components/Caption'
import PracticeChat from '../components/chat/PracticeChat'
import { LessonIcon } from '../components/lessons/LessonCard'
import LessonSessionPanels from '../components/lessons/LessonSessionPanels'

// Quick requests during a lesson. The backend sees they are not answers, so they never count toward the goals.
const helpers = [
  { label: 'Hint', icon: <QuestionCircleOutlined />, text: 'Can you give me a hint for this task?' },
  { label: 'Repeat the task', icon: <RedoOutlined />, text: 'Can you repeat the task, please?' },
  { label: 'Explain the rule', icon: <BulbOutlined />, text: 'Can you explain the rule again, simply, with one more example?' },
]

function LessonHeader({ lesson, state }) {
  const { token } = theme.useToken()
  const navigate = useNavigate()
  return <>
    <Tooltip title="All lessons">
      <Button type="text" shape="circle" icon={<ArrowLeftOutlined />} aria-label="Back to lessons" onClick={() => { void navigate(paths.lessons) }} />
    </Tooltip>
    <LessonIcon lesson={lesson} />
    <Flex vertical className="chat-header-text" style={{ flex: 1 }}>
      <Flex align="center" gap={token.marginXS} style={{ minWidth: 0 }}>
        <Typography.Title level={4} className="page-title" ellipsis style={{ fontSize: token.fontSizeLG }}>{lesson.title}</Typography.Title>
        {state.kind === 'review' && <Tag color="purple">Review</Tag>}
      </Flex>
      <Caption ellipsis={{ tooltip: lesson.goal }}>{state.complete ? 'Complete' : `${state.phase.label} · step ${state.phase.index + 1} of ${state.phase.count}`}</Caption>
    </Flex>
    <Tooltip title={`${state.criteria.filter(item => item.done).length} of ${state.criteria.length} goals met`}>
      <Progress type="circle" size={token.controlHeightLG} percent={state.percent} strokeColor={state.complete ? token.colorSuccess : token.colorPrimary}
        railColor={token.colorFillSecondary} format={percent => <span style={{ fontSize: token.fontSizeSM, fontVariantNumeric: 'tabular-nums' }}>{percent}%</span>}
        aria-label={`Lesson ${state.percent}% complete`} />
    </Tooltip>
  </>
}

function LessonHelpers({ unavailable, chat }) {
  const { token } = theme.useToken()
  return <Flex gap={token.marginXS} wrap justify="center" role="group" aria-label="Lesson help" style={{ paddingBottom: token.paddingXS }}>
    {helpers.map(helper => <Button key={helper.label} size="small" shape="round" icon={helper.icon} disabled={unavailable} onClick={() => { void chat.sendText(helper.text) }}>{helper.label}</Button>)}
  </Flex>
}

/** The live state comes over the voice socket; until it arrives, the state loaded with the page is shown. */
export default function LessonSessionPage() {
  const { lesson, state: initialState, sessionId } = useLoaderData()
  const live = chat => chat.lesson ?? initialState
  const review = initialState.kind === 'review'
  return <PracticeChat
    key={sessionId}
    sessionId={sessionId}
    renderHeader={chat => <LessonHeader lesson={lesson} state={live(chat)} />}
    emptyCopy={{
      title: review ? `Review: ${lesson.title}` : lesson.title,
      description: review
        ? 'A quick check of what you learned, without teaching first. Answer in your own words; if it is not there yet, Mira helps you practise again.'
        : `${lesson.goal} Mira gives you one task at a time. When you make a mistake she quotes your sentence and lets you fix it yourself first.`,
    }}
    starters={[
      { label: review ? 'Start review' : 'Start lesson', icon: <RocketOutlined />, primary: true, text: 'I’m ready to start.' },
      ...(review ? [] : [{ label: 'Explain the rule first', icon: <BulbOutlined />, text: 'Before we start, can you explain the rule simply with one example?' }]),
    ]}
    renderToolbar={({ chat, unavailable }) => !live(chat).complete && <LessonHelpers chat={chat} unavailable={unavailable} />}
    renderPanels={chat => <LessonSessionPanels lesson={lesson} sessionId={sessionId} chat={chat} state={live(chat)} />}
    highlight={chat => live(chat).clue?.sentence}
  />
}
