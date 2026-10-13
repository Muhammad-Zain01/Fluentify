import { AimOutlined, BookOutlined, CalendarOutlined, TrophyOutlined } from '@ant-design/icons'
import { Card, Col, Empty, Flex, Progress, Row, Skeleton, Typography, theme } from 'antd'
import { lazy, Suspense } from 'react'
import MetricCard from '../overview/MetricCard'
import { categoryDistribution } from '../../features/vocabulary/presentation'
import Caption from '../Caption'

// Recharts loads only when the charts are shown.
const PanelHeading = lazy(() => import('../overview/PracticeCharts').then(module => ({ default: module.PanelHeading })))
const DistributionChart = lazy(() => import('../overview/PracticeCharts').then(module => ({ default: module.DistributionChart })))

function percent(part, total) {
  return total ? Math.round((part / total) * 100) : 0
}

/** Four summary cards from /api/vocabulary/stats. */
export function VocabularyMetrics({ stats }) {
  const { token } = theme.useToken()
  if (!stats) return null
  const metrics = [
    { title: 'Total words', value: stats.total, icon: <BookOutlined />, tone: 'purple', caption: 'In your vocabulary' },
    { title: 'Practicing', value: stats.practicing, icon: <AimOutlined />, caption: 'Shown in your sessions' },
    { title: 'Advanced (C1–C2)', value: stats.advanced, icon: <TrophyOutlined />, tone: 'success', caption: `${percent(stats.advanced, stats.total)}% of your list` },
    { title: 'Added this week', value: stats.added_this_week, icon: <CalendarOutlined />, tone: 'warning', caption: 'Last 7 days' },
  ]
  return <Row gutter={[token.margin, token.margin]}>
    {metrics.map(metric => <Col xs={24} sm={12} xl={6} key={metric.title}><MetricCard {...metric} /></Col>)}
  </Row>
}

function LevelBreakdown({ stats }) {
  const { token } = theme.useToken()
  if (!stats.total) return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No words yet" />
  return <Flex vertical gap={token.marginSM} role="list" aria-label="Words by CEFR level">
    {stats.by_level.map(row => {
      const share = percent(row.count, stats.total)
      const label = row.cefr_level || 'No level'
      return <Flex key={label} align="center" gap="small" role="listitem" aria-label={`${label}: ${row.count} words, ${share}%`}>
        <Typography.Text strong style={{ width: token.controlHeightLG + token.marginXS, flexShrink: 0 }}>{label}</Typography.Text>
        <Progress percent={share} showInfo={false} strokeColor={token.colorPrimary} railColor={token.colorFillSecondary} style={{ flex: 1, margin: 0 }} />
        <Caption style={{ fontVariantNumeric: 'tabular-nums', width: 88, textAlign: 'right', flexShrink: 0 }}>
          {share}% ({row.count})
        </Caption>
      </Flex>
    })}
  </Flex>
}

/** Level breakdown and category donut below the table. */
export function VocabularyCharts({ stats }) {
  const { token } = theme.useToken()
  if (!stats) return null
  const distribution = categoryDistribution(stats.by_category)
  const label = `Vocabulary by category: ${distribution.map(row => `${row.name} ${row.value}%`).join(', ')}`
  return <Suspense fallback={<Skeleton active />}>
    <Row gutter={[token.margin, token.margin]}>
      <Col xs={24} xl={12}>
        <Card className="overview-panel">
          <PanelHeading title="Words by Level" description="CEFR level of the words in your list" />
          <LevelBreakdown stats={stats} />
        </Card>
      </Col>
      <Col xs={24} xl={12}>
        <Card className="overview-panel">
          <PanelHeading title="Vocabulary by Category" description="Your largest groups, with the rest under Others" />
          {distribution.length
            ? <DistributionChart data={distribution} value={stats.total} caption="Total words" label={label} />
            : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No words yet" />}
        </Card>
      </Col>
    </Row>
  </Suspense>
}
