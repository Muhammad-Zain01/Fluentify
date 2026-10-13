import { AudioOutlined, BarChartOutlined, BookOutlined, CalendarOutlined, PlusOutlined, SafetyOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Col, Flex, Row, Skeleton, Tag, Tooltip, Typography, theme } from 'antd'
import { lazy, Suspense } from 'react'
import { useLoaderData } from 'react-router'
import PageHeader from '../components/overview/PageHeader'
import MetricCard from '../components/overview/MetricCard'
import { dashboardPreview } from '../features/sessions/dashboardPreview'
import { useCreateSession } from '../features/sessions/useCreateSession'
import { chartDimensions } from '../theme/designSystem'

const PracticeCharts = lazy(() => import('../components/overview/PracticeCharts'))
const DashboardPanels = lazy(() => import('../components/overview/DashboardPanels'))
const icons = { sessions: <AudioOutlined />, speaking: <BarChartOutlined />, grammar: <SafetyOutlined />, vocabulary: <BookOutlined /> }

export default function DashboardPage() {
  const { asOf } = useLoaderData()
  const { token } = theme.useToken()
  const { creating, error, startNewSession } = useCreateSession()
  const now = new Date(asOf)
  return <Flex vertical gap={token.margin} className="page-content overview-page dashboard-page">
    <PageHeader title="Dashboard" description="Welcome back, Zain 👋" action={<Flex gap="small" align="center" wrap>
      <Tooltip title="Learning metrics, charts and lesson lists use sample data while the dashboard design is being developed."><Tag>Preview data</Tag></Tooltip>
      <Flex gap="small" align="center" style={{ padding: token.paddingXS, border: `${token.lineWidth}px solid ${token.colorBorderSecondary}`, borderRadius: token.borderRadius, background: token.colorBgContainer }}><CalendarOutlined /><Typography.Text style={{ fontSize: token.fontSizeSM }}>{now.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' })}</Typography.Text></Flex>
      <Button type="primary" aria-label="New session" icon={<PlusOutlined />} loading={creating} onClick={() => { void startNewSession() }}>New session</Button>
    </Flex>} />
    {error && <Alert type="error" showIcon title={error} />}
    <Row gutter={[token.margin, token.margin]}>
      {dashboardPreview.metrics.map(metric => <Col xs={24} sm={12} xl={6} key={metric.title}><MetricCard {...metric} icon={icons[metric.icon]} caption="vs last month" /></Col>)}
    </Row>
    <Suspense fallback={<Card style={{ minHeight: chartDimensions.loadingHeight }}><Skeleton active paragraph={{ rows: 3 }} /></Card>}>
      <PracticeCharts now={now} />
      <DashboardPanels now={now} creating={creating} onStart={() => { void startNewSession() }} />
    </Suspense>
    <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Sample learning data · Your saved conversations are available in Sessions.</Typography.Text>
  </Flex>
}
