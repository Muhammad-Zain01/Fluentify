import { BulbOutlined, FireOutlined, ClockCircleOutlined, WarningOutlined } from '@ant-design/icons'
import { App, Alert, Button, Card, Col, Flex, Grid, Row, Segmented, Skeleton, Tabs, theme } from 'antd'
import { lazy, Suspense, useState } from 'react'
import { useLoaderData, useRevalidator, useSearchParams } from 'react-router'
import Caption from '../components/Caption'
import MemoryEditModal from '../components/memory/MemoryEditModal'
import MistakeGroupList from '../components/memory/MistakeGroupList'
import PersonalMemoryList from '../components/memory/PersonalMemoryList'
import MetricCard from '../components/overview/MetricCard'
import PageHeader from '../components/overview/PageHeader'
import CefrLevelCard from '../components/personal/CefrLevelCard'
import OverviewTab from '../components/personal/OverviewTab'
import PreviewTag from '../components/personal/PreviewTag'
import SkillScoresCard from '../components/personal/SkillScoresCard'
import { deleteMistakeGroup, deletePersonalMemory } from '../features/memory/api'
import { arrangeMistakes, MISTAKE_CATEGORIES } from '../features/memory/presentation'
import { cefrLevel, smoothedScore } from '../features/personal/cefr'
import {
  previewActivity, previewAssessments, previewMilestones, previewSkillChange, previewSubskills,
} from '../features/personal/preview'
import { chartDimensions } from '../theme/designSystem'

const ProgressTab = lazy(() => import('../components/personal/ProgressTab'))

const TABS = ['overview', 'about', 'mistakes', 'progress']
const CATEGORY_OPTIONS = [{ value: 'all', label: 'All' }, ...MISTAKE_CATEGORIES.map(({ value, label }) => ({ value, label }))]
const SORT_OPTIONS = [{ value: 'frequent', label: 'Most frequent' }, { value: 'recent', label: 'Most recent' }]
// Stat cards: one per row on phones, two on tablets, four from laptops up.
const statColumn = { xs: 24, sm: 12, lg: 6 }

// Sample progress until assessments are stored over time (see features/personal/preview.js).
const level = cefrLevel(smoothedScore(previewAssessments))
const latestScores = previewAssessments.at(-1)

function LoadError({ error, retrying, onRetry }) {
  return <Alert type="error" showIcon title={error} action={<Button size="small" loading={retrying} onClick={onRetry}>Retry</Button>} />
}

function MoreNotShown({ page }) {
  return page.total > page.items.length ? <Caption>Showing the first {page.items.length} of {page.total}.</Caption> : null
}

export default function PersonalPage() {
  const { personal, mistakes } = useLoaderData()
  const { token } = theme.useToken()
  const { message, modal } = App.useApp()
  const mobile = Grid.useBreakpoint().sm === false
  const revalidator = useRevalidator()
  const [searchParams, setSearchParams] = useSearchParams()
  const [editing, setEditing] = useState(null)
  const [pending, setPending] = useState(() => new Set())
  const [category, setCategory] = useState('all')
  const [sort, setSort] = useState('frequent')
  const tab = TABS.includes(searchParams.get('tab')) ? searchParams.get('tab') : 'overview'
  const retrying = revalidator.state === 'loading'
  const size = mobile ? 'large' : 'middle'
  const memories = personal.page?.items ?? []
  const groups = mistakes.page?.items ?? []
  const mistakeCount = groups.reduce((sum, group) => sum + group.occurrence_count, 0)
  const goalCount = memories.filter(item => item.kind === 'goal' && item.status === 'active').length
  const retry = () => revalidator.revalidate()

  function selectTab(key) {
    setSearchParams(params => {
      if (key === 'overview') params.delete('tab')
      else params.set('tab', key)
      return params
    }, { replace: true })
  }

  function setBusy(id, busy) {
    setPending(current => {
      const next = new Set(current)
      if (busy) next.add(id)
      else next.delete(id)
      return next
    })
  }

  function confirmForget({ id, title, content, remove, done }) {
    modal.confirm({
      title, content, okText: 'Forget', okButtonProps: { danger: true },
      onOk: async () => {
        setBusy(id, true)
        try {
          await remove(id)
          message.success(done)
          revalidator.revalidate()
        } catch (error) {
          message.error(error.message || 'This could not be removed.')
        } finally {
          setBusy(id, false)
        }
      },
    })
  }

  const forgetMemory = item => confirmForget({
    id: item.id, remove: deletePersonalMemory, done: `Forgot “${item.label}”`,
    title: `Forget “${item.label}”?`, content: 'Mira will stop using it. It can be remembered again if you mention it in a later session.',
  })

  const forgetGroup = group => confirmForget({
    id: group.id, remove: deleteMistakeGroup, done: `Forgot ${group.label}`,
    title: `Forget ${group.label}?`, content: 'Its count and examples are removed. New mistakes of this kind will start a new count.',
  })

  function saved(item) {
    setEditing(null)
    message.success(`Saved “${item.label}”`)
    revalidator.revalidate()
  }

  const loadErrors = [personal.error, mistakes.error].filter(Boolean)

  const items = [
    {
      key: 'overview',
      label: 'Overview',
      children: loadErrors.length
        ? <LoadError error={loadErrors[0]} retrying={retrying} onRetry={retry} />
        : <OverviewTab memories={memories} groups={groups} subskills={previewSubskills} onShowMistakes={() => selectTab('mistakes')} />,
    },
    {
      key: 'about',
      label: `About you${personal.page ? ` · ${personal.page.total}` : ''}`,
      children: personal.error
        ? <LoadError error={personal.error} retrying={retrying} onRetry={retry} />
        : <Flex vertical gap={token.marginSM}>
          <PersonalMemoryList items={memories} pending={pending} onEdit={setEditing} onDelete={forgetMemory} />
          <MoreNotShown page={personal.page} />
        </Flex>,
    },
    {
      key: 'mistakes',
      label: `Mistakes${mistakes.page ? ` · ${mistakes.page.total}` : ''}`,
      children: mistakes.error
        ? <LoadError error={mistakes.error} retrying={retrying} onRetry={retry} />
        : <Flex vertical gap={token.margin}>
          <Flex justify="space-between" align="center" gap="small" wrap>
            <Segmented size={size} aria-label="Filter mistakes by category" options={CATEGORY_OPTIONS} value={category} onChange={setCategory} />
            <Segmented size={size} aria-label="Sort mistakes" options={SORT_OPTIONS} value={sort} onChange={setSort} />
          </Flex>
          <MistakeGroupList groups={arrangeMistakes(groups, { category, sort })} pending={pending} onDelete={forgetGroup} filtered={category !== 'all'} />
          <MoreNotShown page={mistakes.page} />
        </Flex>,
    },
    {
      key: 'progress',
      label: 'Progress',
      children: <Suspense fallback={<Card style={{ minHeight: chartDimensions.loadingHeight }}><Skeleton active paragraph={{ rows: 4 }} /></Card>}>
        <ProgressTab assessments={previewAssessments} milestones={previewMilestones} level={level} />
      </Suspense>,
    },
  ]

  return <Flex vertical gap={token.margin} className="page-content overview-page personal-page">
    <PageHeader title="Personal" description="Your level, your progress, and what Mira remembers about you." />
    <Row gutter={[token.margin, token.margin]}>
      <Col xs={24} lg={12}><CefrLevelCard level={level} preview /></Col>
      <Col xs={24} lg={12}><SkillScoresCard scores={latestScores} changes={previewSkillChange} preview /></Col>
      <Col {...statColumn}>
        <MetricCard title="Practice this week" icon={<ClockCircleOutlined />} value={previewActivity.minutesThisWeek} suffix="min"
          caption={`Goal ${previewActivity.weeklyGoalMinutes} min`} extra={<PreviewTag />} />
      </Col>
      <Col {...statColumn}>
        <MetricCard title="Day streak" icon={<FireOutlined />} tone="warning" value={previewActivity.streakDays} suffix="days"
          caption={`${previewActivity.sessionsThisMonth} sessions this month`} extra={<PreviewTag />} />
      </Col>
      <Col {...statColumn}>
        <MetricCard title="Mistake groups" icon={<WarningOutlined />} tone="error" value={mistakes.page ? mistakes.page.total : '—'}
          caption={mistakes.page ? `${mistakeCount} ${mistakeCount === 1 ? 'mistake' : 'mistakes'} counted` : 'Unavailable'} />
      </Col>
      <Col {...statColumn}>
        <MetricCard title="Mira remembers" icon={<BulbOutlined />} tone="purple" value={personal.page ? personal.page.total : '—'}
          suffix={personal.page ? 'facts' : undefined}
          caption={personal.page ? `${goalCount} active ${goalCount === 1 ? 'goal' : 'goals'}` : 'Unavailable'} />
      </Col>
    </Row>
    <Card styles={{ body: { paddingTop: token.paddingXS } }}>
      <Tabs activeKey={tab} onChange={selectTab} items={items} />
    </Card>
    <Caption>Cards marked Preview show sample data. Your memories and mistake groups are real.</Caption>
    <MemoryEditModal item={editing} onClose={() => setEditing(null)} onSaved={saved} />
  </Flex>
}
