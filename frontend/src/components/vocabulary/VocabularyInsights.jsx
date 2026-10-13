import { AimOutlined, BookOutlined, CalendarOutlined, TrophyOutlined } from '@ant-design/icons'
import { Col, Row, theme } from 'antd'
import MetricCard from '../overview/MetricCard'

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
