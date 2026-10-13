import { AudioOutlined, CalendarOutlined, CheckCircleOutlined } from '@ant-design/icons'
import { Col, Row, theme } from 'antd'
import MetricCard from './MetricCard'

export default function SessionMetrics({ summary }) {
  const { token } = theme.useToken()
  const metrics = [
    { title: 'Recent sessions', value: summary.total, icon: <AudioOutlined />, caption: 'Latest saved' },
    { title: 'Completed', value: summary.completed, icon: <CheckCircleOutlined />, tone: 'success', caption: `${summary.active} still in progress` },
    { title: 'This week', value: summary.thisWeek, icon: <CalendarOutlined />, tone: 'purple', caption: 'Since Monday' },
  ]
  return <Row gutter={[token.margin, token.margin]}>
    {metrics.map((metric, index) => <Col xs={24} sm={8} key={metric.title} className="reveal-in" style={{ '--reveal-index': index }}><MetricCard {...metric} /></Col>)}
  </Row>
}
