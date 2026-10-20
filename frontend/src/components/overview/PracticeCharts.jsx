import { Card, Col, Empty, Flex, Grid, Row, Segmented, Typography, theme } from 'antd'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { activityRows, durationLabel, PRACTICE_KINDS, practiceMix } from '../../features/dashboard/presentation'
import { chartDimensions, chartPalette } from '../../theme/designSystem'
import Caption from '../Caption'
import PanelHeading from './PanelHeading'

function ActivityTooltip({ active, payload, label }) {
  const { token } = theme.useToken()
  if (!active || !payload?.length) return null
  const total = payload.reduce((sum, item) => sum + item.value, 0)
  return <Card size="small" role="status" styles={{ body: { padding: `${token.paddingXXS}px ${token.paddingXS}px` } }} style={{ boxShadow: token.boxShadowSecondary }}>
    <Flex vertical>
      <Caption>{label}</Caption>
      <Typography.Text strong>{total} min</Typography.Text>
      {payload.filter(item => item.value > 0).map(item => <Caption key={item.dataKey}>{item.name}: {item.value} min</Caption>)}
    </Flex>
  </Card>
}

export function DistributionChart({ data, value, caption, small = false, label }) {
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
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
            isAnimationActive={false}
            onMouseEnter={(_, index) => setActive(index)} onMouseLeave={() => setActive(null)} />
        </PieChart>
      </ResponsiveContainer>
      <Flex vertical justify="center" align="center" className="dashboard-donut-label" style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }} aria-hidden="true">
        <Typography.Text strong style={{ fontSize: token.fontSizeHeading2, fontVariantNumeric: 'tabular-nums' }}>{focused ? `${focused.value}%` : value}</Typography.Text>
        <Caption>{focused ? focused.name : caption}</Caption>
      </Flex>
    </Flex>
    <Flex vertical gap={token.marginXXS} className="session-distribution-legend" onMouseLeave={() => setActive(null)}>
      {data.map((item, index) => <Flex key={item.name} justify="space-between" align="center" gap="small" tabIndex={0} className="chart-legend-row"
        data-dimmed={active != null && active !== index} onMouseEnter={() => setActive(index)} onFocus={() => setActive(index)} onBlur={() => setActive(null)}
        style={{ padding: `${token.paddingXXS}px ${token.paddingXS}px`, borderRadius: token.borderRadiusSM }}>
        <Flex align="center" gap="small">
          <span className="chart-legend-swatch" style={{ background: colors[index], borderRadius: token.borderRadiusXS }} />
          <Caption>{item.name}</Caption>
        </Flex>
        <Typography.Text style={{ fontSize: token.fontSizeSM, fontVariantNumeric: 'tabular-nums' }}>
          {item.value}%{item.count != null && <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}> ({item.count})</Typography.Text>}
        </Typography.Text>
      </Flex>)}
    </Flex>
  </Flex>
}

function NoPractice() {
  return <Flex justify="center" align="center" style={{ minHeight: chartDimensions.plotHeight }}>
    <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No practice in this period yet." />
  </Flex>
}

function PracticeActivity({ rows, weeks, onWeeks }) {
  const { token } = theme.useToken()
  const colors = chartPalette(token)
  const total = rows.reduce((sum, row) => sum + PRACTICE_KINDS.reduce((day, kind) => day + row[kind.key], 0), 0)
  const practised = rows.filter(row => PRACTICE_KINDS.some(kind => row[kind.key] > 0)).length
  const tickStyle = { fill: token.colorTextTertiary, fontSize: token.fontSizeSM, fontFamily: token.fontFamily }
  return <Card className="overview-panel">
    <PanelHeading title="Practice activity" description="Minutes you practised each day"
      action={<Segmented size="small" aria-label="Practice activity time range" value={weeks} onChange={onWeeks} options={[{ value: 4, label: '4 weeks' }, { value: 8, label: '8 weeks' }]} />} />
    <Flex align="baseline" gap="small" wrap style={{ marginBottom: token.marginSM }}>
      <Typography.Text strong style={{ fontSize: token.fontSizeHeading2, lineHeight: 1 }}>{durationLabel(total * 60)}</Typography.Text>
      <Caption>on {practised} of {rows.length} days</Caption>
    </Flex>
    {total === 0 ? <NoPractice /> : <ResponsiveContainer width="100%" height={chartDimensions.plotHeight} minWidth={0}>
      <BarChart data={rows} accessibilityLayer aria-label={`Minutes practised each day over the last ${weeks} weeks`} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke={token.colorBorderSecondary} strokeDasharray="4 4" />
        <XAxis dataKey="label" axisLine={false} tickLine={false} tick={tickStyle} height={28} minTickGap={18} />
        <YAxis allowDecimals={false} axisLine={false} tickLine={false} tick={tickStyle} width={32} />
        <Tooltip content={<ActivityTooltip />} cursor={{ fill: token.colorFillQuaternary }} animationDuration={150} />
        {PRACTICE_KINDS.map((kind, index) => <Bar key={kind.key} dataKey={kind.key} name={kind.label} stackId="practice" fill={colors[index]}
          radius={index === PRACTICE_KINDS.length - 1 ? [3, 3, 0, 0] : 0} isAnimationActive={false} />)}
      </BarChart>
    </ResponsiveContainer>}
  </Card>
}

/** Daily practice minutes and the conversation / lesson / review split over the chosen weeks. */
export default function PracticeCharts({ days }) {
  const { token } = theme.useToken()
  const [weeks, setWeeks] = useState(4)
  const shown = days.slice(-weeks * 7)
  const mix = practiceMix(shown)
  const summary = mix.sectors.map(sector => `${sector.name.toLowerCase()} ${sector.value}%`).join(', ')
  return <Row gutter={[token.margin, token.margin]}>
    <Col xs={24} xl={15}>
      <PracticeActivity rows={activityRows(days, weeks)} weeks={weeks} onWeeks={setWeeks} />
    </Col>
    <Col xs={24} xl={9}>
      <Card className="overview-panel">
        <PanelHeading title="Practice mix" description={`Where your time went in the last ${weeks} weeks`} />
        {mix.total === 0 ? <NoPractice />
          : <DistributionChart data={mix.sectors} value={durationLabel(mix.total)} caption="Total practice" label={`Practice time: ${summary}`} />}
      </Card>
    </Col>
  </Row>
}
