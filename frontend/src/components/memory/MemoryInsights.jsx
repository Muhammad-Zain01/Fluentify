import { CalendarOutlined, DatabaseOutlined, IssuesCloseOutlined, UserOutlined } from '@ant-design/icons'
import { Card, Col, Flex, Progress, Row, Typography, theme } from 'antd'
import { formatMemoryDate, timesLabel } from '../../features/memory/presentation'
import { semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'
import MetricCard from '../overview/MetricCard'
import PanelHeading from '../overview/PanelHeading'

function share(part, total) {
  return total ? Math.round((part / total) * 100) : 0
}

/** Four summary cards: everything remembered, the two kinds of memory, and what is new. */
export function MemoryMetrics({ stats }) {
  const { token } = theme.useToken()
  const metrics = [
    { title: 'Total memories', value: stats.total, icon: <DatabaseOutlined />, caption: 'Everything Mira uses in your sessions' },
    { title: 'About you', value: stats.personal, icon: <UserOutlined />, tone: 'purple', caption: `${share(stats.personal, stats.total)}% of memory · facts, goals and plans` },
    { title: 'Mistake patterns', value: stats.mistakes, icon: <IssuesCloseOutlined />, tone: 'warning', caption: stats.occurrences ? `Counted ${timesLabel(stats.occurrences).toLowerCase()} in total` : 'None counted yet' },
    { title: 'New this week', value: stats.newThisWeek, icon: <CalendarOutlined />, tone: 'success', caption: stats.lastUpdated ? `Last updated ${formatMemoryDate(stats.lastUpdated)}` : 'Nothing remembered yet' },
  ]
  return <Row gutter={[token.margin, token.margin]}>
    {metrics.map(metric => <Col xs={24} sm={12} xl={6} key={metric.title}><MetricCard {...metric} /></Col>)}
  </Row>
}

function BreakdownRow({ label, tone, count, total, detail }) {
  const { token } = theme.useToken()
  const { color } = semanticTone(token, tone)
  return <Flex vertical gap={token.marginXXS} role="listitem">
    <Flex justify="space-between" align="baseline" gap="small">
      <Typography.Text>{label}</Typography.Text>
      <Flex align="baseline" gap={token.marginXS} style={{ flexShrink: 0 }}>
        {detail && <Caption>{detail}</Caption>}
        <Typography.Text strong style={{ fontVariantNumeric: 'tabular-nums' }}>{count}</Typography.Text>
      </Flex>
    </Flex>
    <Progress percent={share(count, total)} showInfo={false} size="small" strokeColor={color} aria-label={`${label}: ${count} of ${total}`} />
  </Flex>
}

/** How the stored memory splits: personal memories by kind, mistake groups by category. */
export function MemoryBreakdown({ stats }) {
  const { token } = theme.useToken()
  return <Card>
    <PanelHeading title="What Mira remembers" description="How your memory is split between you and your mistakes." />
    <Row gutter={[token.marginXL, token.marginLG]}>
      <Col xs={24} lg={12}>
        <Flex vertical gap={token.marginSM}>
          <Flex justify="space-between" align="baseline" gap="small">
            <Typography.Text strong>About you</Typography.Text>
            <Caption>{stats.personal} {stats.personal === 1 ? 'memory' : 'memories'}</Caption>
          </Flex>
          <Flex vertical gap={token.marginSM} role="list" aria-label="Personal memories by type">
            {stats.kinds.map(kind => <BreakdownRow key={kind.key} label={kind.label} tone={kind.tone} count={kind.count} total={stats.personal} />)}
          </Flex>
        </Flex>
      </Col>
      <Col xs={24} lg={12}>
        <Flex vertical gap={token.marginSM}>
          <Flex justify="space-between" align="baseline" gap="small">
            <Typography.Text strong>Mistakes</Typography.Text>
            <Caption>{stats.mistakes} {stats.mistakes === 1 ? 'pattern' : 'patterns'}</Caption>
          </Flex>
          <Flex vertical gap={token.marginSM} role="list" aria-label="Mistake patterns by category">
            {stats.categories.map(category => <BreakdownRow key={category.key} label={category.label} tone={category.tone} count={category.count} total={stats.mistakes}
              detail={category.occurrences ? `seen ${timesLabel(category.occurrences).toLowerCase()}` : null} />)}
          </Flex>
        </Flex>
      </Col>
    </Row>
  </Card>
}
