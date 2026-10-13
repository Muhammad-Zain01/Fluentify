import { CalendarOutlined, PlusOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Flex, Skeleton, Tag, Typography, theme } from 'antd'
import { lazy, Suspense } from 'react'
import { Link, useLoaderData } from 'react-router'
import { paths } from '../app/paths'
import PageHeader from '../components/overview/PageHeader'
import SessionMetrics from '../components/overview/SessionMetrics'
import SessionsTable from '../components/overview/SessionsTable'
import { summarizeSessions, weeklyActivity } from '../features/sessions/presentation'
import { useCreateSession } from '../features/sessions/useCreateSession'
import { chartDimensions } from '../theme/designSystem'

// Chart code is only downloaded on the dashboard, not sessions/chat routes.
const PracticeCharts = lazy(() => import('../components/overview/PracticeCharts'))

export default function DashboardPage() {
  const { sessions, asOf } = useLoaderData()
  const { token } = theme.useToken()
  const { creating, error, startNewSession } = useCreateSession()
  const now = new Date(asOf)
  const summary = summarizeSessions(sessions, now)
  const activity = weeklyActivity(sessions, now)

  return <Flex vertical gap="middle" className="page-content overview-page">
    <PageHeader title="Dashboard" description="Your English practice, one conversation at a time." action={<Tag icon={<CalendarOutlined />}>{now.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' })}</Tag>} />
    <SessionMetrics summary={summary} />
    <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Based on your latest {sessions.length} saved sessions (up to 50), not all-time totals.</Typography.Text>
    {error && <Alert type="error" showIcon title={error} />}

    <Suspense fallback={<Card style={{ minHeight: chartDimensions.loadingHeight }}><Skeleton active paragraph={{ rows: 3 }} /></Card>}>
      <PracticeCharts activity={activity} summary={summary} />
    </Suspense>

    <Card title="Recent conversations" extra={<Link to={paths.sessions}>View all</Link>} styles={{ body: { padding: 0 }, title: { whiteSpace: 'normal', overflowWrap: 'anywhere' } }}>
      <SessionsTable sessions={sessions.slice(0, 5)} compact />
    </Card>
    <Card variant="borderless" style={{ background: token.colorPrimaryBg }}>
      <Flex justify="space-between" align="center" gap="large" wrap>
        <Flex vertical gap="small"><Typography.Title level={4} className="page-title">A little practice goes a long way</Typography.Title><Typography.Text type="secondary">Start a conversation with Mira and make English part of your day.</Typography.Text></Flex>
        <Button type="primary" size="large" icon={<PlusOutlined />} loading={creating} onClick={() => { void startNewSession() }}>New session</Button>
      </Flex>
    </Card>
  </Flex>
}
