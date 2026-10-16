import { ReloadOutlined } from '@ant-design/icons'
import { App, Alert, Button, Card, Flex, Grid, Segmented, Skeleton, Spin, Tabs, theme } from 'antd'
import { lazy, Suspense, useState } from 'react'
import { useLoaderData, useRevalidator, useSearchParams } from 'react-router'
import Caption from '../components/Caption'
import MemoryEditModal from '../components/memory/MemoryEditModal'
import MistakeGroupList from '../components/memory/MistakeGroupList'
import PersonalMemoryList from '../components/memory/PersonalMemoryList'
import PageHeader from '../components/overview/PageHeader'
import LevelOverviewCard, { LevelPlaceholder } from '../components/personal/LevelOverviewCard'
import OverviewTab from '../components/personal/OverviewTab'
import { deleteMistakeGroup, deletePersonalMemory } from '../features/memory/api'
import { arrangeMistakes, MISTAKE_CATEGORIES } from '../features/memory/presentation'
import { insufficientReason, reportComparison, reportCoverage } from '../features/progress/presentation'
import { useProgressReport } from '../features/progress/useProgressReport'
import { chartDimensions } from '../theme/designSystem'

const ProgressTab = lazy(() => import('../components/personal/ProgressTab'))
const ReportComparisonChart = lazy(() => import('../components/personal/ReportComparisonChart'))

const TABS = ['overview', 'about', 'mistakes', 'progress']
const CATEGORY_OPTIONS = [{ value: 'all', label: 'All' }, ...MISTAKE_CATEGORIES.map(({ value, label }) => ({ value, label }))]
const SORT_OPTIONS = [{ value: 'frequent', label: 'Most frequent' }, { value: 'recent', label: 'Most recent' }]

function LoadError({ error, retrying, onRetry }) {
  return <Alert type="error" showIcon title={error} action={<Button size="small" loading={retrying} onClick={onRetry}>Retry</Button>} />
}

function MoreNotShown({ page }) {
  return page.total > page.items.length ? <Caption>Showing the first {page.items.length} of {page.total}.</Caption> : null
}

function ReportAlerts({ report, retrying, onRetry }) {
  const { token } = theme.useToken()
  const alerts = []
  if (report.running) {
    alerts.push(<Alert key="running" type="info" showIcon icon={<Spin size="small" />}
      title="Generating your weekly report…" description="Mira is reviewing your last 7 days of conversations. This usually takes under a minute; you can keep using the app." />)
  }
  if (report.failed && !report.running) {
    alerts.push(<Alert key="failed" type="error" showIcon title={report.failed.error || 'The last report could not be generated.'}
      action={<Button size="small" onClick={report.refresh} loading={report.starting}>Try again</Button>} />)
  }
  if (report.error) {
    alerts.push(<Alert key="error" type="error" showIcon title={report.error} action={<Button size="small" loading={retrying} onClick={onRetry}>Retry</Button>} />)
  }
  if (report.notice) alerts.push(<Alert key="notice" type="info" showIcon closable title={report.notice} />)
  if (report.latest?.status === 'insufficient' && !report.running) {
    alerts.push(<Alert key="insufficient" type="warning" showIcon title={insufficientReason(report.latest)} />)
  }
  return alerts.length ? <Flex vertical gap={token.marginSM}>{alerts}</Flex> : null
}

export default function PersonalPage() {
  const { personal, mistakes, progress, history } = useLoaderData()
  const { token } = theme.useToken()
  const { message, modal } = App.useApp()
  const mobile = Grid.useBreakpoint().sm === false
  const revalidator = useRevalidator()
  const [searchParams, setSearchParams] = useSearchParams()
  const [editing, setEditing] = useState(null)
  const [pending, setPending] = useState(() => new Set())
  const [category, setCategory] = useState('all')
  const [sort, setSort] = useState('frequent')
  const retry = () => revalidator.revalidate()
  const report = useProgressReport(progress, { onFinished: retry })
  const tab = TABS.includes(searchParams.get('tab')) ? searchParams.get('tab') : 'overview'
  const retrying = revalidator.state === 'loading'
  const size = mobile ? 'large' : 'middle'
  const memories = personal.page?.items ?? []
  const groups = mistakes.page?.items ?? []
  // An insufficient latest report has no scores; keep showing the last completed one.
  const shown = report.latest?.status === 'completed' ? report.latest : history.reports[0] ?? null
  const busy = report.starting || Boolean(report.running)

  const generate = <Button type="primary" icon={<ReloadOutlined />} loading={busy} onClick={report.refresh}>
    {busy ? 'Generating…' : shown ? 'Refresh report' : 'Generate report'}
  </Button>
  const placeholder = <LevelPlaceholder title={busy ? 'Generating your first report…' : 'No report yet'}
    description={busy ? 'This usually takes under a minute.' : 'Use Generate report above to review your last 7 days of conversations.'} />

  function selectTab(key) {
    setSearchParams(params => {
      if (key === 'overview') params.delete('tab')
      else params.set('tab', key)
      return params
    }, { replace: true })
  }

  function setBusy(id, value) {
    setPending(current => {
      const next = new Set(current)
      if (value) next.add(id)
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
        : <OverviewTab report={shown} reportPlaceholder={placeholder} memories={memories} groups={groups} onShowMistakes={() => selectTab('mistakes')} />,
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
        <ProgressTab reports={history.reports} error={history.error} />
      </Suspense>,
    },
  ]

  return <Flex vertical gap={token.margin} className="page-content overview-page personal-page">
    <PageHeader title="Personal" description={shown ? `Weekly report · ${reportCoverage(shown)}` : 'Your level, your progress, and what Mira remembers about you.'}
      action={generate} />
    <ReportAlerts report={report} retrying={retrying} onRetry={retry} />
    <LevelOverviewCard report={shown} placeholder={placeholder} />
    {reportComparison(history.reports) && <Suspense fallback={null}>
      <ReportComparisonChart reports={history.reports} />
    </Suspense>}
    <Card styles={{ body: { paddingTop: token.paddingXS } }}>
      <Tabs activeKey={tab} onChange={selectTab} items={items} />
    </Card>
    <MemoryEditModal item={editing} onClose={() => setEditing(null)} onSaved={saved} />
  </Flex>
}
