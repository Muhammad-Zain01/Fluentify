import { BookOutlined, CaretRightOutlined, CommentOutlined, FireFilled, HistoryOutlined, ReadOutlined, RightOutlined } from '@ant-design/icons'
import { Alert, App as AntApp, Avatar, Button, Card, Col, Empty, Flex, Progress, Row, Statistic, Tag, Typography, theme } from 'antd'
import { Link, useNavigate, useRevalidator } from 'react-router'
import { paths } from '../../app/paths'
import { durationLabel, sessionKindLabel, toMinutes, trend } from '../../features/dashboard/presentation'
import { updatePlanItem } from '../../features/lessons/api'
import { useStartLesson } from '../../features/lessons/useStartLesson'
import { changeLabel, timeAgo } from '../../features/progress/presentation'
import { dashboardDimensions, semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'
import MistakeExample from '../MistakeExample'
import { SlotRow } from '../lessons/StudyPlan'
import PanelHeading from './PanelHeading'

const CUSTOM_PREFIX = 'for-you-'
const kindIcons = { conversation: <CommentOutlined />, lesson: <ReadOutlined />, review: <HistoryOutlined /> }
const kindTones = { conversation: 'primary', lesson: 'success', review: 'purple' }

function PanelEmpty({ description, action }) {
  const { token } = theme.useToken()
  return <Flex justify="center" align="center" style={{ flex: 1, paddingBlock: token.paddingLG }}>
    <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={description}>{action}</Empty>
  </Flex>
}

function ViewAll({ to, children = 'View all' }) {
  const { token } = theme.useToken()
  return <Link to={to} style={{ fontSize: token.fontSizeSM }}>{children}</Link>
}

/** A today item as the lesson shape that the study plan's rows expect. */
function itemLesson(item) {
  return {
    id: item.lesson_id,
    title: item.title,
    family: item.family,
    minutes: item.minutes,
    custom: item.lesson_id.startsWith(CUSTOM_PREFIX),
    status: { open: item.resume ? { ...item.resume, kind: 'lesson' } : null },
  }
}

function GoalRing({ today }) {
  const { token } = theme.useToken()
  const minutes = toMinutes(today.seconds)
  const percent = today.goal_minutes ? Math.min(100, Math.round((minutes / today.goal_minutes) * 100)) : 0
  const reached = minutes >= today.goal_minutes
  return <Flex align="center" gap="middle" style={{ marginBottom: token.marginSM }}>
    <Progress type="circle" size={64} percent={percent} status={reached ? 'success' : 'normal'}
      format={() => <Typography.Text strong style={{ fontSize: token.fontSizeSM }}>{minutes}m</Typography.Text>}
      aria-label={`${minutes} of ${today.goal_minutes} minutes practised today`} />
    <Flex vertical gap={token.marginXXS}>
      <Typography.Text strong>{reached ? 'Daily goal reached' : `${Math.max(0, today.goal_minutes - minutes)} min to your daily goal`}</Typography.Text>
      <Flex align="center" gap={token.marginXXS}>
        <FireFilled style={{ color: today.streak_days ? token.colorWarning : token.colorTextQuaternary }} aria-hidden="true" />
        <Caption>{today.streak_days ? `${today.streak_days}-day streak` : 'Practise today to start a streak'}</Caption>
      </Flex>
    </Flex>
  </Flex>
}

function TodayCard({ today, startLesson, starting }) {
  const { token } = theme.useToken()
  const { message } = AntApp.useApp()
  const navigate = useNavigate()
  const revalidator = useRevalidator()
  const nextIndex = today.items.findIndex(item => item.status === 'pending')
  const description = today.has_plan && today.plan_day
    ? `Day ${Math.min(Math.max(today.plan_day, 1), today.plan_days)} of your ${today.plan_days}-day plan`
    : 'Your practice goal and what is due'

  function start(lesson, slot) {
    if (slot.kind === 'review') return startLesson(lesson, { kind: 'review', key: `review-${lesson.id}` })
    if (lesson.status.open) return navigate(paths.lesson(lesson.id, lesson.status.open.session_id))
    return startLesson(lesson, { planItemId: slot.item_id, key: slot.item_id })
  }

  async function skip(slot) {
    try {
      await updatePlanItem(slot.item_id, 'skipped')
      await revalidator.revalidate()
    } catch (error) {
      message.error(error.message || 'The lesson could not be skipped.')
    }
  }

  let list
  if (today.items.length) {
    list = <div className="plan-rows" role="list" aria-label="Today's lessons">
      {today.items.map((item, index) => {
        const key = item.item_id || `review-${item.lesson_id}`
        return <SlotRow key={key} slot={item} lesson={itemLesson(item)} next={index === nextIndex} starting={starting === key}
          onStart={start} onSkip={skip} />
      })}
    </div>
  } else if (today.has_plan) {
    list = <PanelEmpty description="Nothing planned for today. Free practice still counts toward your goal." />
  } else {
    list = <PanelEmpty description="No reviews due. A 30-day plan gives you lessons every day."
      action={<Button type="primary" onClick={() => navigate(paths.lessons)}>Build a study plan</Button>} />
  }
  return <Card className="overview-panel" styles={{ body: { display: 'flex', flexDirection: 'column', height: '100%' } }}>
    <PanelHeading title="Today" description={description} action={<ViewAll to={paths.lessons}>All lessons</ViewAll>} />
    <GoalRing today={today} />
    <div style={{ borderTop: `${token.lineWidth}px solid ${token.colorBorderSecondary}`, paddingTop: token.paddingSM, flex: 1, display: 'flex', flexDirection: 'column' }}>
      {list}
    </div>
  </Card>
}

function SkillRow({ skill }) {
  const { token } = theme.useToken()
  const change = changeLabel(skill.change)
  return <Flex vertical gap={2} role="listitem">
    <Flex justify="space-between" align="center" gap="small">
      <Typography.Text style={{ fontSize: token.fontSizeSM }}>{skill.label}</Typography.Text>
      <Flex align="center" gap={token.marginXS}>
        {change && <Caption type={skill.change > 0 ? 'success' : 'secondary'}>{change}</Caption>}
        <Tag variant="filled" color={skill.level ? 'blue' : 'default'} style={{ marginInlineEnd: 0, minWidth: 36, textAlign: 'center' }}>{skill.level?.code ?? '—'}</Tag>
      </Flex>
    </Flex>
    <Progress percent={skill.score ?? 0} showInfo={false} size={{ height: 6 }} railColor={token.colorFillSecondary}
      aria-label={skill.score == null ? `${skill.label}: not enough evidence` : `${skill.label}: ${skill.score} out of 100`} style={{ margin: 0 }} />
  </Flex>
}

function SkillsCard({ level }) {
  const { token } = theme.useToken()
  const navigate = useNavigate()
  if (!level) {
    return <Card className="overview-panel" styles={{ body: { display: 'flex', flexDirection: 'column', height: '100%' } }}>
      <PanelHeading title="Skills" description="Grammar, vocabulary, naturalness, coherence and fluency" />
      <PanelEmpty description="No report yet. A weekly report scores your skills from your conversations."
        action={<Button type="primary" onClick={() => navigate(paths.personal)}>Generate a report</Button>} />
    </Card>
  }
  const date = level.completed_at ? new Date(level.completed_at).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : null
  return <Card className="overview-panel">
    <PanelHeading title="Skills" description={date ? `From your report on ${date}` : 'From your latest report'} action={<ViewAll to={paths.personal}>Open report</ViewAll>} />
    <Flex vertical gap={token.marginSM} role="list" aria-label="Skill scores">
      {level.skills.map(skill => <SkillRow key={skill.key} skill={skill} />)}
    </Flex>
  </Card>
}

function FocusAreasCard({ areas, startLesson, starting }) {
  const { token } = theme.useToken()
  return <Card className="overview-panel" styles={{ body: { display: 'flex', flexDirection: 'column', height: '100%' } }}>
    <PanelHeading title="Focus areas" description="Mistakes that keep coming back" action={areas.length > 0 && <ViewAll to={`${paths.memory}?tab=mistakes`}>View all</ViewAll>} />
    {areas.length === 0
      ? <PanelEmpty description="No recurring mistakes yet. They appear here as you practise." />
      : <Flex vertical role="list" aria-label="Focus areas">
        {areas.map((area, index) => <Flex vertical gap={token.marginXS} key={area.pattern_key} role="listitem"
          style={{ paddingBlock: token.paddingSM, borderTop: index ? `${token.lineWidth}px solid ${token.colorBorderSecondary}` : undefined, paddingTop: index ? token.paddingSM : 0 }}>
          <Flex justify="space-between" align="flex-start" gap="small">
            <Flex vertical gap={2} className="dashboard-row-copy">
              <Typography.Text strong>{area.label}</Typography.Text>
              <Caption>{area.count} {area.count === 1 ? 'time' : 'times'} · last {timeAgo(area.last_seen_at)}</Caption>
            </Flex>
            {area.lesson_id && <Button size="small" icon={<CaretRightOutlined />} loading={starting === `focus-${area.pattern_key}`}
              onClick={() => startLesson({ id: area.lesson_id }, { key: `focus-${area.pattern_key}` })} aria-label={`Practise ${area.label}`}>Practise</Button>}
          </Flex>
          {area.example && <MistakeExample said={area.example.said} better={area.example.better} />}
        </Flex>)}
      </Flex>}
  </Card>
}

function VocabularyCard({ vocabulary }) {
  const { token } = theme.useToken()
  const navigate = useNavigate()
  const added = trend(vocabulary.added_this_month, vocabulary.added_last_month)
  const stat = (title, value, extra) => <Col span={8}>
    <Statistic title={<Caption>{title}</Caption>} value={value} styles={{ content: { fontSize: token.fontSizeHeading3, fontVariantNumeric: 'tabular-nums' } }} />
    {extra}
  </Col>
  return <Card className="overview-panel" styles={{ body: { display: 'flex', flexDirection: 'column', height: '100%' } }}>
    <PanelHeading title="Vocabulary" description="Words and phrases you are building" action={vocabulary.total > 0 && <ViewAll to={paths.vocabulary}>Open</ViewAll>} />
    {vocabulary.total === 0
      ? <PanelEmpty description="No saved words yet." action={<Button type="primary" icon={<BookOutlined />} onClick={() => navigate(paths.vocabulary)}>Add vocabulary</Button>} />
      : <Row gutter={token.marginSM}>
        {stat('Saved', vocabulary.total)}
        {stat('Practising', vocabulary.practising, <Caption>in sessions</Caption>)}
        {stat('This month', vocabulary.added_this_month, added && <Caption type={added.direction === 'up' ? 'success' : 'secondary'}>{added.label} vs last month</Caption>)}
      </Row>}
  </Card>
}

function sessionPath(session) {
  return session.kind !== 'conversation' && session.lesson_id ? paths.lesson(session.lesson_id, session.id) : paths.practice(session.id)
}

function RecentSessionsCard({ sessions }) {
  const { token } = theme.useToken()
  const navigate = useNavigate()
  return <Card className="overview-panel" styles={{ body: { display: 'flex', flexDirection: 'column', height: '100%' } }}>
    <PanelHeading title="Recent sessions" description="Your latest conversations, lessons and reviews" action={sessions.length > 0 && <ViewAll to={paths.sessions} />} />
    {sessions.length === 0
      ? <PanelEmpty description="No sessions yet." action={<Button type="primary" onClick={() => navigate(paths.sessions)}>Start practising</Button>} />
      : <Flex vertical role="list" aria-label="Recent sessions">
        {sessions.map((session, index) => {
          const title = session.title?.trim() || 'Untitled session'
          return <Flex key={session.id} gap="small" align="center" role="listitem" className="dashboard-list-row"
            style={{ minHeight: dashboardDimensions.listRow, paddingBlock: token.paddingXS, borderTop: index ? `${token.lineWidth}px solid ${token.colorBorderSecondary}` : undefined }}>
            <Avatar shape="square" size={dashboardDimensions.listAvatar} icon={kindIcons[session.kind]} style={{ ...semanticTone(token, kindTones[session.kind]), flexShrink: 0 }} aria-hidden="true" />
            <Flex vertical gap={2} className="dashboard-row-copy">
              <Typography.Text strong ellipsis={{ tooltip: title }}>{title}</Typography.Text>
              <Caption>{[sessionKindLabel(session.kind), session.seconds > 0 && durationLabel(session.seconds), timeAgo(session.started_at)].filter(Boolean).join(' · ')}</Caption>
            </Flex>
            <Button type="text" size="small" icon={<RightOutlined />} aria-label={`Open ${title}`} onClick={() => navigate(sessionPath(session))} />
          </Flex>
        })}
      </Flex>}
  </Card>
}

/** Today's work, skills, recurring mistakes, vocabulary and recent sessions from `/api/dashboard`. */
export default function DashboardPanels({ dashboard }) {
  const { token } = theme.useToken()
  const { starting, error, startLesson, clearError } = useStartLesson()
  return <Flex vertical gap={token.margin}>
    {error && <Alert type="error" showIcon closable title={error} onClose={clearError} />}
    {/* Today's lesson rows need room for their actions, so it takes the wider column. */}
    <Row gutter={[token.margin, token.margin]}>
      <Col xs={24} xl={14}><TodayCard today={dashboard.today} startLesson={startLesson} starting={starting} /></Col>
      <Col xs={24} xl={10}>
        <Flex vertical gap={token.margin} style={{ height: '100%' }}>
          <SkillsCard level={dashboard.level} />
          <VocabularyCard vocabulary={dashboard.vocabulary} />
        </Flex>
      </Col>
    </Row>
    <Row gutter={[token.margin, token.margin]}>
      <Col xs={24} lg={12}><FocusAreasCard areas={dashboard.focus_areas} startLesson={startLesson} starting={starting} /></Col>
      <Col xs={24} lg={12}><RecentSessionsCard sessions={dashboard.recent_sessions} /></Col>
    </Row>
  </Flex>
}
