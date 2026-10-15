import { AudioOutlined, CalendarOutlined } from '@ant-design/icons'
import { Col, Row, theme } from 'antd'
import MetricCard from './MetricCard'

export default function SessionMetrics({ summary }) {
  const { token } = theme.useToken()
  const metrics = [
    { title: 'Recent sessions', value: summary.total, icon: <AudioOutlined />, caption: 'Latest saved' },
    { title: 'This week', value: summary.thisWeek, icon: <CalendarOutlined />, tone: 'purple', caption: 'Since Monday' },
  ]
  return <Row gutter={[token.margin, token.margin]}>
    {metrics.map(metric => <Col xs={24} sm={12} key={metric.title}><MetricCard {...metric} /></Col>)}
  </Row>
}
