import { CalendarOutlined, ClockCircleOutlined, ReadOutlined, TrophyOutlined } from '@ant-design/icons'
import { Card, Col, Flex, Row, Skeleton, Typography, theme } from 'antd'
import { lazy, Suspense } from 'react'
import { useLoaderData, useRevalidator } from 'react-router'
import PageHeader from '../components/overview/PageHeader'
import MetricCard from '../components/overview/MetricCard'
import DashboardCreditsCard from '../components/overview/DashboardCreditsCard'
import DashboardPanels from '../components/overview/DashboardPanels'
import { calendarDate, durationLabel, greeting, levelTrend, toMinutes, trend } from '../features/dashboard/presentation'
import { chartDimensions } from '../theme/designSystem'

const PracticeCharts = lazy(() => import('../components/overview/PracticeCharts'))
// Four stat cards: one per row on phones, two per row on tablets, all four in one row from laptops up.
const statColumn = { xs: 24, sm: 12, lg: 6 }

function LevelMetric({ level }) {
  if (!level) return <MetricCard title="Your level" icon={<TrophyOutlined />} value="—" caption="Generate a report to see your level" />
  const previous = level.previous ? `from ${level.previous.code} · ` : ''
  return <MetricCard title="Your level" icon={<TrophyOutlined />} value={level.current.code} suffix={level.current.name}
    trend={levelTrend(level)} caption={`${previous}${level.current.progress}% through ${level.current.code}`} />
}

function PracticeMetric({ practice, today }) {
  const last = practice.last_7_days_seconds
  const change = trend(toMinutes(last), toMinutes(practice.previous_7_days_seconds), value => `${value} min`)
  const streak = today.streak_days ? `${today.streak_days}-day streak` : 'No streak yet'
  return <MetricCard title="Last 7 days" icon={<ClockCircleOutlined />} tone="warning" value={durationLabel(last)}
    trend={change} caption={`${streak} · vs the 7 days before`} />
}

function LessonsMetric({ lessons }) {
  const due = lessons.reviews_due
  return <MetricCard title="Lessons mastered" icon={<ReadOutlined />} tone="purple" value={lessons.mastered}
    suffix={lessons.completed ? `of ${lessons.completed} finished` : undefined}
    caption={due ? `${due} ${due === 1 ? 'review' : 'reviews'} due today` : lessons.in_progress ? `${lessons.in_progress} in progress` : 'No reviews due'} />
}

export default function DashboardPage() {
  const dashboard = useLoaderData()
  const { token } = theme.useToken()
  const revalidator = useRevalidator()
  const { credits } = dashboard
  return <Flex vertical gap={token.margin} className="page-content overview-page dashboard-page">
    <PageHeader title="Dashboard" description={greeting(dashboard.learner.name)} action={<Flex gap="small" align="center" style={{ padding: token.paddingXS, border: `${token.lineWidth}px solid ${token.colorBorderSecondary}`, borderRadius: token.borderRadius, background: token.colorBgContainer }}><CalendarOutlined /><Typography.Text style={{ fontSize: token.fontSizeSM }}>{calendarDate(dashboard.today.date).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' })}</Typography.Text></Flex>} />
    <Row gutter={[token.margin, token.margin]}>
      <Col {...statColumn}><LevelMetric level={dashboard.level} /></Col>
      <Col {...statColumn}><PracticeMetric practice={dashboard.practice} today={dashboard.today} /></Col>
      <Col {...statColumn}><LessonsMetric lessons={dashboard.lessons} /></Col>
      <Col {...statColumn}>
        <DashboardCreditsCard credits={credits.remaining == null ? null : { remaining: credits.remaining, used: credits.used }}
          error={credits.error} loading={revalidator.state === 'loading'} onRetry={() => revalidator.revalidate()} />
      </Col>
    </Row>
    <Suspense fallback={<Card style={{ minHeight: chartDimensions.loadingHeight }}><Skeleton active paragraph={{ rows: 3 }} /></Card>}>
      <PracticeCharts days={dashboard.practice.days} />
    </Suspense>
    <DashboardPanels dashboard={dashboard} />
  </Flex>
}
