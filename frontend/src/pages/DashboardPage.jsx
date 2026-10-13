import { AudioOutlined, BarChartOutlined, BookOutlined, CalendarOutlined, SafetyOutlined } from '@ant-design/icons'
import { Card, Col, Flex, Row, Skeleton, Typography, theme } from 'antd'
import { lazy, Suspense } from 'react'
import { useLoaderData } from 'react-router'
import PageHeader from '../components/overview/PageHeader'
import MetricCard from '../components/overview/MetricCard'
import { dashboardPreview } from '../features/sessions/dashboardPreview'
import { chartDimensions } from '../theme/designSystem'

const PracticeCharts = lazy(() => import('../components/overview/PracticeCharts'))
const MetricSparkline = lazy(() => import('../components/overview/PracticeCharts').then(module => ({ default: module.MetricSparkline })))
const icons = { sessions: <AudioOutlined />, speaking: <BarChartOutlined />, grammar: <SafetyOutlined />, vocabulary: <BookOutlined /> }

export default function DashboardPage() {
  const { asOf } = useLoaderData()
  const { token } = theme.useToken()
  const now = new Date(asOf)
  return <Flex vertical gap={token.margin} className="page-content overview-page dashboard-page">
    <PageHeader title="Dashboard" description="Welcome back, Zain 👋" action={<Flex gap="small" align="center" style={{ padding: token.paddingXS, border: `${token.lineWidth}px solid ${token.colorBorderSecondary}`, borderRadius: token.borderRadius, background: token.colorBgContainer }}><CalendarOutlined /><Typography.Text style={{ fontSize: token.fontSizeSM }}>{now.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' })}</Typography.Text></Flex>} />
    <Row gutter={[token.margin, token.margin]}>
      {dashboardPreview.metrics.map((metric, index) => <Col xs={24} sm={12} xl={6} key={metric.title} className="reveal-in" style={{ '--reveal-index': index }}>
        <MetricCard {...metric} icon={icons[metric.icon]} caption="vs last month" chart={<Suspense fallback={null}><MetricSparkline data={metric.history} label={`${metric.title} trend over the last eight weeks`} /></Suspense>} />
      </Col>)}
    </Row>
    <Suspense fallback={<Card style={{ minHeight: chartDimensions.loadingHeight }}><Skeleton active paragraph={{ rows: 3 }} /></Card>}>
      <PracticeCharts now={now} />
    </Suspense>
    <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Sample learning data · Your saved conversations are available in Sessions.</Typography.Text>
  </Flex>
}
