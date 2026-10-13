import { Badge, Card, Col, Empty, Flex, Row, Typography, theme } from 'antd'
import { Bar, BarChart, CartesianGrid, LabelList, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { chartDimensions } from '../../theme/designSystem'

function ChartTooltip({ active, payload }) {
  if (!active || !payload?.length) return null
  const item = payload[0]
  return <Card size="small" role="status" aria-live="polite">
    <Flex vertical gap="small">
      <Typography.Text strong>{item.payload.date || item.name}</Typography.Text>
      <Typography.Text>{item.value} session{item.value === 1 ? '' : 's'}</Typography.Text>
    </Flex>
  </Card>
}

export default function PracticeCharts({ activity, summary }) {
  const { token } = theme.useToken()
  const tickStyle = { fill: token.colorTextSecondary, fontSize: token.fontSizeSM, fontFamily: token.fontFamily }
  const maximum = Math.max(1, ...activity.map(day => day.count))
  const distribution = [
    { name: 'Completed', value: summary.completed, fill: token.colorSuccess },
    { name: 'Active', value: summary.active, fill: token.colorPrimary },
  ]

  return <Row gutter={[token.margin, token.margin]}>
    <Col xs={24} lg={15}>
      <Card title="Weekly practice" extra={<Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Last 7 days</Typography.Text>} className="overview-panel" styles={{ title: { whiteSpace: 'normal', overflowWrap: 'anywhere' } }}>
        <ResponsiveContainer width="100%" height={chartDimensions.plotHeight} minWidth={0}>
          <BarChart data={activity} accessibilityLayer aria-label="Sessions created each day over the last seven days" margin={{ top: 16, right: 4, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} stroke={token.colorBorderSecondary} />
            <XAxis dataKey="label" axisLine={false} tickLine={false} tick={tickStyle} height={28} interval="preserveStartEnd" minTickGap={8} />
            <YAxis allowDecimals={false} domain={[0, maximum]} tickCount={3} axisLine={false} tickLine={false} tick={tickStyle} width={24} />
            <Tooltip content={<ChartTooltip />} cursor={{ fill: token.colorFillAlter }} />
            <Bar dataKey="count" name="Sessions" fill={token.colorPrimary} maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false}>
              <LabelList dataKey="count" position="top" fill={token.colorTextSecondary} fontSize={token.fontSizeSM} fontFamily={token.fontFamily} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </Card>
    </Col>
    <Col xs={24} lg={9}>
      <Card title="Session overview" className="overview-panel">
        {summary.total ? <Flex gap="middle" align="center" className="session-distribution">
          <Flex className="session-donut">
            <ResponsiveContainer width="100%" height={chartDimensions.plotHeight} minWidth={0}>
              <PieChart accessibilityLayer aria-label={`${summary.completed} completed and ${summary.active} active sessions`}>
                <Pie data={distribution} dataKey="value" nameKey="name" innerRadius="64%" outerRadius="88%" startAngle={90} endAngle={-270} stroke={token.colorBgContainer} strokeWidth={2} isAnimationActive={false} />
                <Tooltip content={<ChartTooltip />} />
              </PieChart>
            </ResponsiveContainer>
            <Flex vertical justify="center" align="center" className="session-donut-label" aria-hidden="true">
              <Typography.Text strong style={{ fontSize: token.fontSizeHeading2 }}>{summary.total}</Typography.Text>
              <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>sessions</Typography.Text>
            </Flex>
          </Flex>
          <Flex vertical gap="middle" className="session-distribution-legend">
            {distribution.map(item => <Flex key={item.name} justify="space-between" align="center" gap="small">
              <Badge color={item.fill} text={<Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{item.name}</Typography.Text>} />
              <Typography.Text strong>{item.value}</Typography.Text>
            </Flex>)}
          </Flex>
        </Flex> : <Flex align="center" justify="center" style={{ minHeight: chartDimensions.plotHeight }}><Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Start your first session" /></Flex>}
      </Card>
    </Col>
  </Row>
}
