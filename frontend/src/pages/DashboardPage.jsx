import { BarChartOutlined, BookOutlined, CalendarOutlined, SafetyOutlined } from '@ant-design/icons'
import { Card, Col, Flex, Row, Skeleton, Typography, theme } from 'antd'
import { lazy, Suspense } from 'react'
import { useLoaderData } from 'react-router'
import PageHeader from '../components/overview/PageHeader'
import MetricCard from '../components/overview/MetricCard'
import DashboardCreditsCard from '../components/overview/DashboardCreditsCard'
import { dashboardPreview } from '../features/sessions/dashboardPreview'
import { useDashboardCredits } from '../features/dashboard/useDashboardCredits'
import { chartDimensions } from '../theme/designSystem'
import Caption from '../components/Caption'

const PracticeCharts = lazy(() => import('../components/overview/PracticeCharts'))
// Four stat cards: one per row on phones, two per row on tablets, all four in one row from laptops up.
const statColumn = { xs: 24, sm: 12, lg: 6 }
const icons = { speaking: <BarChartOutlined />, grammar: <SafetyOutlined />, vocabulary: <BookOutlined /> }

export default function DashboardPage() {
  const { asOf } = useLoaderData()
  const { token } = theme.useToken()
  const dashboardCredits = useDashboardCredits()
  const now = new Date(asOf)
  return <Flex vertical gap={token.margin} className="page-content overview-page dashboard-page">
    <PageHeader title="Dashboard" description="Welcome back, Zain 👋" action={<Flex gap="small" align="center" style={{ padding: token.paddingXS, border: `${token.lineWidth}px solid ${token.colorBorderSecondary}`, borderRadius: token.borderRadius, background: token.colorBgContainer }}><CalendarOutlined /><Typography.Text style={{ fontSize: token.fontSizeSM }}>{now.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' })}</Typography.Text></Flex>} />
    <Row gutter={[token.margin, token.margin]}>
      {dashboardPreview.metrics.map(metric => <Col {...statColumn} key={metric.title}>
        <MetricCard {...metric} icon={icons[metric.icon]} caption="vs last month" />
      </Col>)}
      <Col {...statColumn}>
        <DashboardCreditsCard {...dashboardCredits} onRetry={dashboardCredits.retry} />
      </Col>
    </Row>
    <Suspense fallback={<Card style={{ minHeight: chartDimensions.loadingHeight }}><Skeleton active paragraph={{ rows: 3 }} /></Card>}>
      <PracticeCharts now={now} />
    </Suspense>
    <Caption>Sample learning data · Your saved conversations are available in Sessions.</Caption>
  </Flex>
}
