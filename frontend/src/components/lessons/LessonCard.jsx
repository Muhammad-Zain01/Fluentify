import {
  CheckCircleFilled, ClockCircleOutlined, CommentOutlined, DeleteOutlined, FlagOutlined, HistoryOutlined, NodeIndexOutlined,
  SafetyCertificateOutlined, TeamOutlined, ThunderboltOutlined,
} from '@ant-design/icons'
import { Avatar, Button, Card, Flex, Progress, Tag, Tooltip, Typography, theme } from 'antd'
import { familyInfo, LESSON_LEVELS, lessonAction, minutesLabel, reviewLabel } from '../../features/lessons/presentation'
import { semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'

const familyIcons = { fix: <SafetyCertificateOutlined />, grow: <NodeIndexOutlined />, style: <CommentOutlined />, roleplay: <TeamOutlined /> }

export function LessonIcon({ lesson, size }) {
  const { token } = theme.useToken()
  const family = familyInfo(lesson.family)
  return <Avatar shape="square" size={size ?? token.controlHeight} icon={lesson.custom ? <ThunderboltOutlined /> : familyIcons[lesson.family]}
    style={{ ...semanticTone(token, lesson.custom ? 'warning' : family.tone), flexShrink: 0 }} aria-hidden="true" />
}

export function LessonTags({ lesson }) {
  const { token } = theme.useToken()
  const family = familyInfo(lesson.family)
  return <Flex gap={token.marginXXS} wrap>
    {lesson.custom && <Tag color="warning">For you</Tag>}
    <Tag style={semanticTone(token, family.tone)}>{family.short}</Tag>
    <Tooltip title={LESSON_LEVELS[lesson.level]}><Tag>{lesson.level}</Tag></Tooltip>
  </Flex>
}

export function ReviewTag({ review }) {
  if (!review) return null
  const color = review.mastered ? 'success' : review.due ? 'warning' : 'default'
  return <Tag color={color} icon={<HistoryOutlined />}>{reviewLabel(review)}</Tag>
}

export default function LessonCard({ lesson, starting, onOpen, onStart, onDelete }) {
  const { token } = theme.useToken()
  const status = lesson.status
  const percent = status.open?.percent ?? (status.completed ? 100 : 0)
  const done = Boolean(status.completed)
  return <Card hoverable className="lesson-card" onClick={() => onOpen(lesson)}
    styles={{ body: { padding: token.padding, height: '100%', display: 'flex', flexDirection: 'column', gap: token.marginSM } }}>
    <Flex justify="space-between" align="flex-start" gap="small">
      <Flex align="center" gap="small" wrap style={{ minWidth: 0 }}>
        <LessonIcon lesson={lesson} />
        <LessonTags lesson={lesson} />
      </Flex>
      {done && <Tooltip title="Completed"><CheckCircleFilled style={{ color: token.colorSuccess, fontSize: token.fontSizeHeading4 }} aria-label="Completed" /></Tooltip>}
      {onDelete && !done && <Tooltip title="Delete this lesson">
        <Button type="text" size="small" danger icon={<DeleteOutlined />} aria-label={`Delete ${lesson.title}`} onClick={event => { event.stopPropagation(); onDelete(lesson) }} />
      </Tooltip>}
    </Flex>
    <Flex vertical gap={token.marginXXS} className="lesson-card-copy">
      <Typography.Title level={5} className="page-title" style={{ fontSize: token.fontSizeHeading4 }}>{lesson.title}</Typography.Title>
      <Typography.Paragraph type="secondary" ellipsis={{ rows: 2 }} style={{ marginBottom: 0 }}>{lesson.goal}</Typography.Paragraph>
    </Flex>
    <Flex gap="middle" wrap align="center">
      <Caption><ClockCircleOutlined /> {minutesLabel(lesson.minutes)}</Caption>
      <Caption><FlagOutlined /> {lesson.criteria.length} goals</Caption>
      <ReviewTag review={status.review} />
    </Flex>
    <Flex vertical gap={token.marginXS} className="lesson-card-footer">
      {percent > 0 && <Flex align="center" gap="small">
        <Progress percent={percent} showInfo={false} size={{ height: 6 }} strokeColor={done ? token.colorSuccess : token.colorPrimary} railColor={token.colorFillSecondary}
          aria-label={`${percent}% complete`} style={{ margin: 0, flex: 1 }} />
        <Caption style={{ fontVariantNumeric: 'tabular-nums' }}>{done && !status.open ? 'Done' : `${percent}%`}</Caption>
      </Flex>}
      <Button block type={status.open?.percent > 0 || status.review?.due ? 'primary' : 'default'} loading={starting} onClick={event => { event.stopPropagation(); onStart(lesson) }}>
        {lessonAction(status)}
      </Button>
    </Flex>
  </Card>
}
