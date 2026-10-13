import { Badge, Card, Col, Flex, Grid, Row, Select, Typography, theme } from 'antd'
import { useState } from 'react'
import { Area, AreaChart, CartesianGrid, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { dashboardPreview, previewProgress } from '../../features/sessions/dashboardPreview'
import { chartDimensions, chartPalette } from '../../theme/designSystem'

export function PanelHeading({ title, description, action }) {
  const { token } = theme.useToken()
  return <Flex justify="space-between" align="flex-start" gap="small" wrap className="dashboard-panel-heading">
    <Flex vertical gap={token.marginXXS} className="dashboard-row-copy">
      <Typography.Title level={4} className="page-title" style={{ fontSize: token.fontSizeLG }}>{title}</Typography.Title>
      {description && <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{description}</Typography.Text>}
    </Flex>
    {action}
  </Flex>
}

function ChartTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null
  const item = payload[0]
  return <Card size="small" role="status">
    <Flex vertical gap="small">
      <Typography.Text strong>{label || item.name}</Typography.Text>
      <Typography.Text>{item.name === 'Speaking score' ? `${item.value} / 100` : `${item.value}%`}</Typography.Text>
    </Flex>
  </Card>
}

export function DistributionChart({ data, value, caption, small = false, label }) {
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  const colors = chartPalette(token)
  const size = small || screens.sm === false ? chartDimensions.vocabularyDonut : chartDimensions.categoryDonut
  return <Flex align="center" gap="middle" className="dashboard-distribution" style={{ minHeight: size }}>
    <Flex className="dashboard-donut" style={{ position: 'relative', width: size, height: size, flexShrink: 0 }}>
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <PieChart accessibilityLayer aria-label={label}>
          <Pie data={data.map((item, index) => ({ ...item, fill: colors[index] }))} dataKey="value" nameKey="name" innerRadius="69%" outerRadius="96%" startAngle={90} endAngle={-270} stroke={token.colorBgContainer} strokeWidth={2} isAnimationActive={false} />
          <Tooltip content={<ChartTooltip />} />
        </PieChart>
      </ResponsiveContainer>
      <Flex vertical justify="center" align="center" className="dashboard-donut-label" style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }} aria-hidden="true">
        <Typography.Text strong style={{ fontSize: token.fontSizeHeading2 }}>{value}</Typography.Text>
        <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{caption}</Typography.Text>
      </Flex>
    </Flex>
    <Flex vertical gap={small ? token.marginSM : token.margin} className="session-distribution-legend">
      {data.map((item, index) => <Flex key={item.name} justify="space-between" align="center" gap="small">
        <Badge color={colors[index]} text={<Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{item.name}</Typography.Text>} />
        <Typography.Text style={{ fontSize: token.fontSizeSM }}>{item.value}%</Typography.Text>
      </Flex>)}
    </Flex>
  </Flex>
}

export default function PracticeCharts({ now }) {
  const { token } = theme.useToken()
  const [weeks, setWeeks] = useState(8)
  const tickStyle = { fill: token.colorTextTertiary, fontSize: token.fontSizeSM, fontFamily: token.fontFamily }
  return <Row gutter={[token.margin, token.margin]}>
    <Col xs={24} xl={14}>
      <Card className="overview-panel">
        <PanelHeading title="Speaking Progress" description="Your speaking score over time" action={<Select size="small" aria-label="Speaking progress time range" value={weeks} onChange={setWeeks} options={[{ value: 8, label: 'Last 8 weeks' }, { value: 4, label: 'Last 4 weeks' }]} />} />
        <ResponsiveContainer width="100%" height={chartDimensions.plotHeight} minWidth={0}>
          <AreaChart data={previewProgress(now, weeks)} accessibilityLayer aria-label="Sample speaking scores over time, out of 100" margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid stroke={token.colorBorderSecondary} />
            <XAxis dataKey="label" axisLine={false} tickLine={false} tick={tickStyle} height={28} minTickGap={18} />
            <YAxis domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} axisLine={false} tickLine={false} tick={tickStyle} width={28} />
            <Tooltip content={<ChartTooltip />} />
            <Area type="linear" dataKey="score" name="Speaking score" stroke={token.colorPrimary} strokeWidth={2} fill={token.colorPrimary} fillOpacity={0.12} dot={{ r: 3.5, fill: token.colorPrimary, stroke: token.colorBgContainer, strokeWidth: 1.5 }} activeDot={{ r: 5 }} isAnimationActive={false} />
          </AreaChart>
        </ResponsiveContainer>
      </Card>
    </Col>
    <Col xs={24} xl={10}>
      <Card className="overview-panel">
        <PanelHeading title="Practice by Category" description="Time spent in each practice area" />
        <DistributionChart data={dashboardPreview.categories} value="12.5h" caption="Total practice" label="Sample practice distribution: conversation 38%, pronunciation 22%, grammar 18%, listening 12%, vocabulary 10%" />
      </Card>
    </Col>
  </Row>
}
