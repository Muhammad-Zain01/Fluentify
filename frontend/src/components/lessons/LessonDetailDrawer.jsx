import { BulbOutlined, CheckCircleFilled, ClockCircleOutlined, FlagOutlined, RightOutlined, TeamOutlined, TrophyOutlined } from '@ant-design/icons'
import { Button, Card, Divider, Drawer, Flex, Grid, Progress, Statistic, Steps, Tag, Typography, theme } from 'antd'
import { useNavigate } from 'react-router'
import { paths } from '../../app/paths'
import { familyInfo, LESSON_LEVELS, lessonAction } from '../../features/lessons/presentation'
import { formatMemoryDate } from '../../features/memory/presentation'
import Caption from '../Caption'
import MistakeExample from '../MistakeExample'
import { LessonIcon, LessonTags, ReviewTag } from './LessonCard'
import LessonVocabulary from './LessonVocabulary'

function Section({ title, children }) {
  const { token } = theme.useToken()
  return <Flex vertical gap={token.marginXS}>
    <Typography.Text strong>{title}</Typography.Text>
    {children}
  </Flex>
}

export function ScenarioCard({ scenario }) {
  const { token } = theme.useToken()
  return <Card size="small" styles={{ body: { padding: token.paddingSM } }}>
    <Flex vertical gap={token.marginXXS}>
      <Typography.Text>{scenario.setting}</Typography.Text>
      <Caption><strong>You:</strong> {scenario.learner_role}</Caption>
      <Caption><strong>Mira:</strong> {scenario.mira_role}</Caption>
    </Flex>
  </Card>
}

export default function LessonDetailDrawer({ lesson, onClose, onStart, starting }) {
  const { token } = theme.useToken()
  const mobile = Grid.useBreakpoint().sm === false
  const navigate = useNavigate()
  const open = Boolean(lesson)
  const status = lesson?.status
  return <Drawer open={open} onClose={onClose} size={mobile ? '100%' : 460} destroyOnHidden
    title={lesson && <Flex align="center" gap="small" style={{ minWidth: 0 }}>
      <LessonIcon lesson={lesson} />
      <Typography.Text strong ellipsis style={{ fontSize: token.fontSizeHeading4 }}>{lesson.title}</Typography.Text>
    </Flex>}
    footer={lesson && <Button type="primary" block size="large" loading={starting} onClick={() => onStart(lesson)}>{lessonAction(status)}</Button>}>
    {lesson && <Flex vertical gap={token.marginLG} className="lesson-detail">
      <Flex vertical gap={token.marginSM}>
        <Flex gap={token.marginXXS} wrap><LessonTags lesson={lesson} /><ReviewTag review={status.review} /></Flex>
        <Typography.Paragraph style={{ marginBottom: 0, fontSize: token.fontSizeLG }}>{lesson.goal}</Typography.Paragraph>
        <Caption>{familyInfo(lesson.family).description}</Caption>
      </Flex>

      <Card size="small" styles={{ body: { padding: token.paddingSM } }}>
        <Flex justify="space-around" gap="middle" wrap>
          <Statistic title={<><ClockCircleOutlined /> Usual time</>} value={lesson.minutes} suffix="min" />
          <Statistic title={<><FlagOutlined /> Goals</>} value={lesson.criteria.length} />
          <Statistic title={<><TrophyOutlined /> Best</>} value={status.best} suffix="%" />
        </Flex>
      </Card>

      {lesson.scenario && <Section title={<><TeamOutlined /> The scene</>}><ScenarioCard scenario={lesson.scenario} /></Section>}

      <Section title="How the lesson goes">
        <Steps orientation="vertical" size="small" current={-1} items={lesson.steps.map(title => ({ title }))} />
      </Section>

      <Section title="You’ll finish when you…">
        <Flex vertical gap={token.marginXS} role="list" aria-label="Completion criteria">
          {lesson.criteria.map((criterion, index) => <Flex key={criterion.id} align="baseline" gap={token.marginXS} role="listitem">
            <Tag style={{ fontVariantNumeric: 'tabular-nums' }}>{index + 1}</Tag>
            <Typography.Text>{criterion.label}</Typography.Text>
          </Flex>)}
        </Flex>
      </Section>

      <Section title={<><BulbOutlined /> The rule</>}>
        <Typography.Text type="secondary">{lesson.rule}</Typography.Text>
        {lesson.contrasts?.length > 0 && <Flex vertical gap={token.marginXXS}>
          {lesson.contrasts.map(contrast => <Caption key={contrast}>· {contrast}</Caption>)}
        </Flex>}
      </Section>

      {lesson.expressions?.length > 0 && <Section title="Target phrases">
        <Flex gap={token.marginXXS} wrap>{lesson.expressions.map(phrase => <Tag key={phrase}>{phrase}</Tag>)}</Flex>
      </Section>}
      <LessonVocabulary vocabulary={lesson.vocabulary} />
      {lesson.prerequisites?.length > 0 && <Caption>Builds on {lesson.prerequisites.length} vocabulary lessons. Your study plan puts those first.</Caption>}
      {lesson.model_sentences?.length > 0 && <Section title="Model sentences">
        {lesson.model_sentences.map(sentence => <Typography.Text key={sentence}>{sentence}</Typography.Text>)}
      </Section>}

      {lesson.examples?.length > 0 && <Section title={lesson.custom ? 'From your conversations' : 'Common mistakes'}>
        <Flex vertical gap={token.marginSM}>
          {lesson.examples.map((example, index) => <Card key={index} size="small" styles={{ body: { padding: token.paddingSM } }}><MistakeExample {...example} /></Card>)}
        </Flex>
      </Section>}

      {status.recent.length > 0 && <>
        <Divider style={{ margin: 0 }} />
        <Section title="Your attempts">
          <Flex vertical role="list" aria-label="Your attempts">
            {status.recent.map((attempt, index) => {
              const completed = attempt.status === 'completed'
              return <Flex key={attempt.attempt_id} align="center" gap="small" role="listitem"
                style={{ paddingBlock: token.paddingXS, borderTop: index ? `${token.lineWidth}px solid ${token.colorSplit}` : undefined }}>
                <Flex vertical gap={token.marginXXS} style={{ flex: 1, minWidth: 0 }}>
                  <Flex align="center" gap={token.marginXS} wrap>
                    {completed && <CheckCircleFilled style={{ color: token.colorSuccess }} aria-label="Completed" />}
                    <Typography.Text>{formatMemoryDate(attempt.started_at)}</Typography.Text>
                    {attempt.kind === 'review' && <Tag>Review</Tag>}
                    {attempt.phase && !completed && <Caption>· {attempt.phase}</Caption>}
                  </Flex>
                  <Progress percent={attempt.percent} size="small" strokeColor={completed ? token.colorSuccess : token.colorPrimary} style={{ margin: 0 }} />
                </Flex>
                <Button type="text" size="small" icon={<RightOutlined />} iconPlacement="end" onClick={() => { void navigate(paths.lesson(lesson.id, attempt.session_id)) }}>
                  {completed || attempt.status === 'left' ? 'Open' : 'Continue'}
                </Button>
              </Flex>
            })}
          </Flex>
        </Section>
      </>}
      <Caption>{LESSON_LEVELS[lesson.level]} ({lesson.level}) · Speak or type. Mira gives one task at a time and lets you fix your own mistakes first.</Caption>
    </Flex>}
  </Drawer>
}
