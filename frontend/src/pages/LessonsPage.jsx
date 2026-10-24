import { CheckCircleOutlined, HistoryOutlined, RiseOutlined, SearchOutlined, ThunderboltOutlined } from '@ant-design/icons'
import { App as AntApp, Avatar, Button, Card, Col, Empty, Flex, Grid, Input, Pagination, Row, Select, Tag, Typography, theme } from 'antd'
import { useEffect, useMemo, useState } from 'react'
import { useLoaderData, useNavigate, useRevalidator, useSearchParams } from 'react-router'
import { paths } from '../app/paths'
import Caption from '../components/Caption'
import CanvasSegmented from '../components/CanvasSegmented'
import LessonCard from '../components/lessons/LessonCard'
import LessonDetailDrawer from '../components/lessons/LessonDetailDrawer'
import LessonGenerator from '../components/lessons/LessonGenerator'
import StudyPlan from '../components/lessons/StudyPlan'
import MetricCard from '../components/overview/MetricCard'
import PageHeader from '../components/overview/PageHeader'
import PanelHeading from '../components/overview/PanelHeading'
import { buildPlan, deleteLesson, updatePlanItem } from '../features/lessons/api'
import { filterLessons, LESSON_FAMILIES, LESSON_LEVELS, LESSON_TRACKS, startChoice, summarizeLessons } from '../features/lessons/presentation'
import { useStartLesson } from '../features/lessons/useStartLesson'
import { timesLabel } from '../features/memory/presentation'
import { semanticTone } from '../theme/designSystem'

const statColumn = { xs: 24, sm: 12, lg: 6 }
const cardColumn = { xs: 24, md: 12, xl: 8 }

function ForYouCard({ needs, onGenerate }) {
  const { token } = theme.useToken()
  const personal = needs.some(need => need.personal)
  return <Card styles={{ body: { padding: token.paddingLG } }} style={{ borderColor: token.colorPrimaryBorder, background: token.colorPrimaryBg }}>
    <Flex justify="space-between" align="center" gap="middle" wrap>
      <Flex gap="middle" align="flex-start" style={{ flex: '1 1 320px', minWidth: 0 }}>
        <Avatar shape="square" size={token.controlHeightLG} icon={<ThunderboltOutlined />} style={{ ...semanticTone(token, 'warning'), flexShrink: 0 }} aria-hidden="true" />
        <Flex vertical gap={token.marginXS} style={{ minWidth: 0 }}>
          <Typography.Title level={4} className="page-title" style={{ fontSize: token.fontSizeHeading4 }}>A lesson written for your needs</Typography.Title>
          <Typography.Text type="secondary">
            {personal ? 'Mira writes one focused lesson around the mistakes she remembers from your conversations, using your own sentences.'
              : 'Pick what you want to improve and Mira writes one focused lesson with clear goals around it.'}
          </Typography.Text>
          <Flex gap={token.marginXXS} wrap aria-label={personal ? 'Your top needs' : 'Popular needs'}>
            {needs.slice(0, 4).map(need => <Tag key={need.lesson_id} variant="outlined">{need.label}{need.count > 0 && ` · ${timesLabel(need.count).toLowerCase()}`}</Tag>)}
          </Flex>
        </Flex>
      </Flex>
      <Button type="primary" size="large" icon={<ThunderboltOutlined />} onClick={onGenerate}>Generate my lesson</Button>
    </Flex>
  </Card>
}

function LessonGrid({ items, starting, onOpen, onStart, onDelete }) {
  const { token } = theme.useToken()
  return <Row gutter={[token.margin, token.margin]} role="list">
    {items.map(lesson => <Col {...cardColumn} key={lesson.id} role="listitem">
      <LessonCard lesson={lesson} starting={starting === lesson.id} onOpen={onOpen} onStart={onStart} onDelete={onDelete} />
    </Col>)}
  </Row>
}

export default function LessonsPage() {
  const { lessons, needs, mistakes_error: mistakesError, reviews_due: reviewsDue, plan: loadedPlan, planError } = useLoaderData()
  const { token } = theme.useToken()
  const mobile = Grid.useBreakpoint().sm === false
  const { message, modal } = AntApp.useApp()
  const navigate = useNavigate()
  const revalidator = useRevalidator()
  const { starting, error, startLesson, clearError } = useStartLesson()
  const [searchParams, setSearchParams] = useSearchParams()
  const [generating, setGenerating] = useState(false)
  const [building, setBuilding] = useState(false)
  const [builtPlan, setBuiltPlan] = useState(null)
  // “Next lesson” links here with ?next=<id> to open that lesson's details.
  const [openId, setOpenId] = useState(() => searchParams.get('next'))
  const family = searchParams.get('focus') || 'all'
  const query = searchParams.get('q') || ''
  const level = searchParams.get('level') || 'all'
  const track = searchParams.get('track') || 'all'
  const plan = builtPlan ?? loadedPlan
  const lessonsById = useMemo(() => new Map(lessons.map(lesson => [lesson.id, lesson])), [lessons])
  const custom = lessons.filter(lesson => lesson.custom)
  const library = lessons.filter(lesson => !lesson.custom)
  const visible = filterLessons(library, { family, query, level, track })
  const pageSize = 18
  const page = Math.min(Math.max(1, Number(searchParams.get('page')) || 1), Math.max(1, Math.ceil(visible.length / pageSize)))
  const pageItems = visible.slice((page - 1) * pageSize, page * pageSize)
  const summary = summarizeLessons(lessons)
  const opened = lessonsById.get(openId) || null

  useEffect(() => {
    if (!error) return
    message.error(error)
    clearError()
  }, [error, message, clearError])

  function updateParam(name, value, fallback) {
    setSearchParams(params => {
      if (value && value !== fallback) params.set(name, value)
      else params.delete(name)
      if (name !== 'page') params.delete('page')
      return params
    }, { replace: true })
  }

  function start(lesson) {
    const choice = startChoice(lesson.status)
    if (choice.resume) return navigate(paths.lesson(lesson.id, choice.resume))
    return startLesson(lesson, { kind: choice.kind })
  }

  function startSlot(lesson, slot) {
    if (slot.kind === 'review') return startLesson(lesson, { kind: 'review', key: `review-${lesson.id}` })
    const open = lesson.status.open
    if (open?.percent > 0 && open.kind === 'lesson') return navigate(paths.lesson(lesson.id, open.session_id))
    return startLesson(lesson, { planItemId: slot.item_id, key: slot.item_id })
  }

  async function build(perDay) {
    setBuilding(true)
    try {
      const response = await buildPlan({ perDay })
      setBuiltPlan(response.plan)
      message.success('Your 30-day plan is ready. Start with today’s lessons.')
    } catch (buildError) {
      message.error(buildError.message || 'The plan could not be built.')
    } finally {
      setBuilding(false)
    }
  }

  async function skip(slot) {
    try {
      await updatePlanItem(slot.item_id, 'skipped')
      setBuiltPlan(null)
      await revalidator.revalidate()
    } catch (skipError) {
      message.error(skipError.message || 'The lesson could not be skipped.')
    }
  }

  function confirmDelete(lesson) {
    modal.confirm({
      title: `Delete “${lesson.title}”?`,
      content: 'The lesson is removed from your lessons. Its conversations stay in Sessions.',
      okText: 'Delete', okButtonProps: { danger: true },
      onOk: async () => {
        await deleteLesson(lesson.id)
        message.success('Lesson deleted')
        await revalidator.revalidate()
      },
    })
  }

  const gridProps = { starting, onOpen: lesson => setOpenId(lesson.id), onStart: start }

  return <Flex vertical gap={token.marginLG} className="page-content overview-page lessons-page">
    <PageHeader title="Lessons" description="Deliberate practice: fix your own mistakes, repeat in new sentences, and come back to it on schedule." />

    <Row gutter={[token.margin, token.margin]}>
      <Col {...statColumn}><MetricCard title="Completed" value={summary.completed} suffix={`of ${lessons.length}`} icon={<CheckCircleOutlined />} tone="success" caption="Lessons with every goal met" /></Col>
      <Col {...statColumn}><MetricCard title="In progress" value={summary.inProgress} icon={<RiseOutlined />} caption="Pick up where you left off" /></Col>
      <Col {...statColumn}><MetricCard title="Reviews due" value={reviewsDue} icon={<HistoryOutlined />} tone="purple" caption={`${summary.mastered} mastered after every review`} /></Col>
      <Col {...statColumn}><MetricCard title="Made for you" value={summary.custom} icon={<ThunderboltOutlined />} tone="warning" caption="Written from your needs" /></Col>
    </Row>

    <StudyPlan plan={plan} planError={planError} needs={needs} lessonsById={lessonsById} building={building} starting={starting}
      onBuild={perDay => { void build(perDay) }} onStart={startSlot} onSkip={slot => { void skip(slot) }} />

    <ForYouCard needs={needs} onGenerate={() => setGenerating(true)} />

    {custom.length > 0 && <Flex vertical>
      <PanelHeading title="Your lessons" description="Written from your needs. Delete one when you no longer need it." />
      <LessonGrid items={custom} {...gridProps} onDelete={confirmDelete} />
    </Flex>}

    <Flex vertical>
      <PanelHeading title="Lesson library" description="Fix mistakes, grow your range with connectors and styles, and use it all in role-plays." />
      <Flex justify="space-between" align="center" gap="small" wrap style={{ marginBottom: token.margin }}>
        <CanvasSegmented value={family} onChange={value => updateParam('focus', value, 'all')} aria-label="Filter lessons by type"
          options={[{ value: 'all', label: 'All' }, ...LESSON_FAMILIES.map(({ value, label, short }) => ({ value, label: mobile ? short : label }))]} style={{ maxWidth: '100%' }} />
        <Input className="lessons-search" size={mobile ? 'large' : 'middle'} prefix={<SearchOutlined />} placeholder="Search lessons…" aria-label="Search lessons" allowClear
          value={query} onChange={event => updateParam('q', event.target.value, '')} />
      </Flex>
      <Flex gap="small" wrap style={{ marginBottom: token.margin }}>
        <Select aria-label="Filter lessons by level" value={level} onChange={value => updateParam('level', value, 'all')}
          options={[{ value: 'all', label: 'All levels' }, ...Object.entries(LESSON_LEVELS).map(([value, label]) => ({ value, label: `${value} · ${label}` }))]} />
        <Select aria-label="Filter lessons by track" value={track} onChange={value => updateParam('track', value, 'all')}
          options={[{ value: 'all', label: 'All tracks' }, ...Object.entries(LESSON_TRACKS).map(([value, label]) => ({ value, label }))]} />
        <Typography.Text type="secondary">{visible.length} lessons</Typography.Text>
      </Flex>
      {visible.length ? <LessonGrid items={pageItems} {...gridProps} />
        : <Card><Empty description="No lessons match these filters.">
          <Button onClick={() => setSearchParams({}, { replace: true })}>Clear filters</Button>
        </Empty></Card>}
      {visible.length > pageSize && <Pagination current={page} pageSize={pageSize} total={visible.length} showSizeChanger={false}
        onChange={value => updateParam('page', String(value), '1')} style={{ marginTop: token.margin }} aria-label="Lesson library pages" />}
    </Flex>

    <Caption>Each lesson runs as a normal conversation, so it also appears in Sessions. Finished lessons come back as short reviews after 1, 3, 7 and 14 days.</Caption>

    <LessonDetailDrawer lesson={opened} starting={starting === opened?.id}
      onClose={() => { setOpenId(null); updateParam('next', null) }} onStart={start} />
    {generating && <LessonGenerator open needs={needs} library={library} mistakesError={mistakesError} starting={Boolean(starting)}
      onClose={() => setGenerating(false)} onCreated={() => { void revalidator.revalidate() }} onStart={lesson => { void startLesson(lesson) }} />}
  </Flex>
}
