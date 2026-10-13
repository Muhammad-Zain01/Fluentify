import { AudioOutlined, CalendarOutlined, CheckCircleOutlined, MessageOutlined } from '@ant-design/icons'
import { Col, Row, theme } from 'antd'
import MetricCard from './MetricCard'

export default function SessionMetrics({ summary }) {
  const { token } = theme.useToken()
  const metrics = [
    { title: 'Recent sessions', value: summary.total, icon: <AudioOutlined />, caption: 'Latest saved' },
    { title: 'Completed', value: summary.completed, icon: <CheckCircleOutlined />, tone: 'success', caption: `${summary.active} still in progress` },
    { title: 'Messages', value: summary.messages, icon: <MessageOutlined />, tone: 'error', caption: 'Across recent sessions' },
    { title: 'This week', value: summary.thisWeek, icon: <CalendarOutlined />, tone: 'purple', caption: 'Since Monday' },
  ]
  return <Row gutter={[token.marginSM, token.marginSM]}>
    {metrics.map(metric => <Col xs={12} lg={6} key={metric.title}><MetricCard {...metric} /></Col>)}
  </Row>
}
