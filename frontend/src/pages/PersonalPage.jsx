import { ReloadOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Flex, Skeleton, theme } from 'antd'
import { lazy, Suspense } from 'react'
import { useLoaderData, useRevalidator } from 'react-router'
import PageHeader from '../components/overview/PageHeader'
import CopyReportButton from '../components/personal/CopyReportButton'
import LevelOverviewCard, { LevelPlaceholder } from '../components/personal/LevelOverviewCard'
import ReportGenerating from '../components/personal/ReportGenerating'
import WeeklyReportCard from '../components/personal/WeeklyReportCard'
import { historyPoints, insufficientReason, reportCoverage } from '../features/progress/presentation'
import { useProgressReport } from '../features/progress/useProgressReport'
import { chartDimensions } from '../theme/designSystem'

const ProgressCard = lazy(() => import('../components/personal/ProgressCard'))

function ReportAlerts({ report, retrying, onRetry }) {
  const { token } = theme.useToken()
  const alerts = []
  if (report.running) {
    alerts.push(<ReportGenerating key="running" startedAt={report.running.created_at} />)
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
  const { progress, history } = useLoaderData()
  const { token } = theme.useToken()
  const revalidator = useRevalidator()
  const retry = () => revalidator.revalidate()
  const report = useProgressReport(progress, { onFinished: retry })
  const retrying = revalidator.state === 'loading'
  // An insufficient latest report has no scores; keep showing the last completed one.
  const shown = report.latest?.status === 'completed' ? report.latest : history.reports[0] ?? null
  const busy = report.starting || Boolean(report.running)

  const generate = <Button type="primary" icon={<ReloadOutlined />} loading={busy} onClick={report.refresh}>
    {busy ? 'Generating…' : shown ? 'Refresh report' : 'Generate report'}
  </Button>
  const placeholder = <LevelPlaceholder title={busy ? 'Generating your first report…' : 'No report yet'}
    description={busy ? 'This usually takes under a minute.' : 'Use Generate report above to review your last 7 days of conversations.'} />

  return <Flex vertical gap={token.margin} className="page-content overview-page personal-page">
    <PageHeader title="Personal" description={shown ? `Weekly report · ${reportCoverage(shown)}` : 'Your level, your progress, and your weekly report.'}
      action={<Flex gap="small" wrap><CopyReportButton report={shown} history={history.reports} />{generate}</Flex>} />
    <ReportAlerts report={report} retrying={retrying} onRetry={retry} />
    <LevelOverviewCard report={shown} placeholder={placeholder} />
    <WeeklyReportCard report={shown} placeholder={placeholder} details={history.error
      ? <Alert type="error" showIcon title={history.error} />
      : historyPoints(history.reports).length > 0 && <Suspense fallback={<Card style={{ minHeight: chartDimensions.loadingHeight }}><Skeleton active paragraph={{ rows: 4 }} /></Card>}>
        <ProgressCard reports={history.reports} />
      </Suspense>} />
  </Flex>
}
