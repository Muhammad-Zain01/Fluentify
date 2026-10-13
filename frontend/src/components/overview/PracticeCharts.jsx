import { ArrowUpOutlined } from '@ant-design/icons'
import { Card, Col, Flex, Grid, Row, Segmented, Tag, Typography, theme } from 'antd'
import { useId, useState } from 'react'
import { Area, AreaChart, CartesianGrid, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { dashboardPreview, previewProgress } from '../../features/sessions/dashboardPreview'
import { useReducedMotion } from '../../lib/motion'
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
  const { token } = theme.useToken()
  if (!active || !payload?.length) return null
  return <Card size="small" role="status" styles={{ body: { padding: `${token.paddingXXS}px ${token.paddingXS}px` } }} style={{ boxShadow: token.boxShadowSecondary }}>
    <Flex vertical>
      <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{label}</Typography.Text>
      <Typography.Text strong>{payload[0].value} / 100</Typography.Text>
    </Flex>
  </Card>
}

function AreaGradient({ id, color }) {
  return <defs>
    <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stopColor={color} stopOpacity={0.22} />
      <stop offset="100%" stopColor={color} stopOpacity={0} />
    </linearGradient>
  </defs>
}

export function MetricSparkline({ data, label }) {
  const { token } = theme.useToken()
  const reduced = useReducedMotion()
  const gradient = useId()
  return <div role="img" aria-label={label} style={{ width: chartDimensions.sparklineWidth, height: chartDimensions.sparklineHeight }}>
    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
      <AreaChart data={data.map(value => ({ value }))} margin={{ top: 2, right: 2, bottom: 2, left: 2 }}>
        <AreaGradient id={gradient} color={token.colorPrimary} />
        <YAxis hide domain={['dataMin - 4', 'dataMax + 2']} />
        <Area type="monotone" dataKey="value" stroke={token.colorPrimary} strokeWidth={1.5} fill={`url(#${gradient})`} dot={false} activeDot={false} isAnimationActive={!reduced} animationDuration={900} />
      </AreaChart>
    </ResponsiveContainer>
  </div>
}

export function DistributionChart({ data, value, caption, small = false, label }) {
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  const reduced = useReducedMotion()
  const [active, setActive] = useState(null)
  const colors = chartPalette(token)
  const size = small || screens.sm === false ? chartDimensions.vocabularyDonut : chartDimensions.categoryDonut
  const focused = active == null ? null : data[active]
  const sectors = data.map((item, index) => ({ ...item, fill: colors[index], fillOpacity: active == null || active === index ? 1 : 0.25 }))
  return <Flex align="center" gap="large" className="dashboard-distribution" style={{ minHeight: size }}>
    <Flex className="dashboard-donut" style={{ position: 'relative', width: size, height: size, flexShrink: 0 }}>
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <PieChart accessibilityLayer aria-label={label}>
          <Pie data={sectors} dataKey="value" nameKey="name" innerRadius="76%" outerRadius="100%" paddingAngle={2} cornerRadius={4} startAngle={90} endAngle={-270} stroke="none"
            isAnimationActive={!reduced} animationDuration={800}
            onMouseEnter={(_, index) => setActive(index)} onMouseLeave={() => setActive(null)} />
        </PieChart>
      </ResponsiveContainer>
      <Flex vertical justify="center" align="center" className="dashboard-donut-label" style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }} aria-hidden="true">
        <Typography.Text strong style={{ fontSize: token.fontSizeHeading2, fontVariantNumeric: 'tabular-nums' }}>{focused ? `${focused.value}%` : value}</Typography.Text>
        <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{focused ? focused.name : caption}</Typography.Text>
      </Flex>
    </Flex>
    <Flex vertical gap={token.marginXXS} className="session-distribution-legend" onMouseLeave={() => setActive(null)}>
      {data.map((item, index) => <Flex key={item.name} justify="space-between" align="center" gap="small" tabIndex={0} className="chart-legend-row"
        data-dimmed={active != null && active !== index} onMouseEnter={() => setActive(index)} onFocus={() => setActive(index)} onBlur={() => setActive(null)}
        style={{ padding: `${token.paddingXXS}px ${token.paddingXS}px`, borderRadius: token.borderRadiusSM }}>
        <Flex align="center" gap="small">
          <span className="chart-legend-swatch" style={{ background: colors[index], borderRadius: token.borderRadiusXS }} />
          <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{item.name}</Typography.Text>
        </Flex>
        <Typography.Text style={{ fontSize: token.fontSizeSM, fontVariantNumeric: 'tabular-nums' }}>{item.value}%</Typography.Text>
      </Flex>)}
    </Flex>
  </Flex>
}

function SpeakingProgress({ now }) {
  const { token } = theme.useToken()
  const reduced = useReducedMotion()
  const gradient = useId()
  const [weeks, setWeeks] = useState(8)
  const data = previewProgress(now, weeks)
  const latest = data.at(-1).score
  const tickStyle = { fill: token.colorTextTertiary, fontSize: token.fontSizeSM, fontFamily: token.fontFamily }
  return <Card className="overview-panel">
    <PanelHeading title="Speaking Progress" description="Your speaking score over time" action={<Segmented size="small" aria-label="Speaking progress time range" value={weeks} onChange={setWeeks} options={[{ value: 4, label: '4 weeks' }, { value: 8, label: '8 weeks' }]} />} />
    <Flex align="baseline" gap="small" wrap style={{ marginBottom: token.marginSM }}>
      <Typography.Text strong style={{ fontSize: token.fontSizeHeading2, lineHeight: 1 }}>{latest}</Typography.Text>
      <Typography.Text type="secondary">/ 100</Typography.Text>
      <Tag variant="filled" color="success" icon={<ArrowUpOutlined />} style={{ marginInlineEnd: 0 }}>{latest - data[0].score} pts</Tag>
      <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>since {data[0].label}</Typography.Text>
    </Flex>
    <ResponsiveContainer width="100%" height={chartDimensions.plotHeight} minWidth={0}>
      <AreaChart data={data} accessibilityLayer aria-label="Sample speaking scores over time, out of 100" margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <AreaGradient id={gradient} color={token.colorPrimary} />
        <CartesianGrid vertical={false} stroke={token.colorBorderSecondary} strokeDasharray="4 4" />
        <XAxis dataKey="label" axisLine={false} tickLine={false} tick={tickStyle} height={28} minTickGap={18} />
        <YAxis domain={[0, 100]} ticks={[0, 50, 100]} axisLine={false} tickLine={false} tick={tickStyle} width={28} />
        <Tooltip content={<ChartTooltip />} cursor={{ stroke: token.colorTextQuaternary, strokeDasharray: '3 3' }} animationDuration={150} />
        <Area key={weeks} type="monotone" dataKey="score" name="Speaking score" stroke={token.colorPrimary} strokeWidth={2} fill={`url(#${gradient})`} dot={false}
          activeDot={{ r: 5, fill: token.colorPrimary, stroke: token.colorBgContainer, strokeWidth: 2 }} isAnimationActive={!reduced} animationDuration={700} />
      </AreaChart>
    </ResponsiveContainer>
  </Card>
}

export default function PracticeCharts({ now }) {
  const { token } = theme.useToken()
  return <Row gutter={[token.margin, token.margin]}>
    <Col xs={24} xl={14} className="reveal-in" style={{ '--reveal-index': 4 }}>
      <SpeakingProgress now={now} />
    </Col>
    <Col xs={24} xl={10} className="reveal-in" style={{ '--reveal-index': 5 }}>
      <Card className="overview-panel">
        <PanelHeading title="Practice by Category" description="Time spent in each practice area" />
        <DistributionChart data={dashboardPreview.categories} value="12.5h" caption="Total practice" label="Sample practice distribution: conversation 38%, pronunciation 22%, grammar 18%, listening 12%, vocabulary 10%" />
      </Card>
    </Col>
  </Row>
}
