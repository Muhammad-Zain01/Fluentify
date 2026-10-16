import { Badge, Card, Col, Divider, Flex, Row, Typography, theme } from 'antd'
import { useId } from 'react'
import { Area, AreaChart, Bar, CartesianGrid, ComposedChart, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from 'recharts'
import { formatMemoryDate } from '../../features/memory/presentation'
import { CEFR_SCALE, cefrCode, historyPoints, levelMilestones, levelRange, reportComparison } from '../../features/progress/presentation'
import Caption from '../Caption'

// Both charts share one height; six skill rows fit with room for the level axis.
const CHART_HEIGHT = 140
const tickLabel = value => CEFR_SCALE[value - 1]?.code ?? ''

function describe(value) {
  return value == null ? 'No evidence' : `${cefrCode(value)} · ${value.toFixed(2)}`
}

function ChartTooltip({ children }) {
  const { token } = theme.useToken()
  return <Card size="small" role="status" styles={{ body: { padding: `${token.paddingXXS}px ${token.paddingXS}px` } }} style={{ boxShadow: token.boxShadowSecondary }}>
    <Flex vertical>{children}</Flex>
  </Card>
}

function LevelTooltip({ active, payload }) {
  if (!active || !payload?.length) return null
  const point = payload[0].payload
  return <ChartTooltip>
    <Caption>{point.label}</Caption>
    <Typography.Text strong>{point.level} · {point.value.toFixed(2)}</Typography.Text>
    {point.milestone && <Caption>{point.index === 0 ? 'Started here' : `Reached ${point.level}`}</Caption>}
  </ChartTooltip>
}

function ComparisonTooltip({ active, payload }) {
  const { token } = theme.useToken()
  if (!active || !payload?.length) return null
  const row = payload[0].payload
  const change = row.previous != null && row.latest != null ? Math.round((row.latest - row.previous) * 100) : null
  return <ChartTooltip>
    <Typography.Text strong>{row.label}</Typography.Text>
    <Caption>Previous: {describe(row.previous)}</Caption>
    <Caption>Latest: {describe(row.latest)}</Caption>
    {change != null && <Typography.Text style={{
      fontSize: token.fontSizeSM,
      color: change > 0 ? token.colorSuccessText : change < 0 ? token.colorErrorText : token.colorTextSecondary,
    }}>{change === 0 ? 'No change' : `${change > 0 ? '+' : '−'}${Math.abs(change)}% of a level`}</Typography.Text>}
  </ChartTooltip>
}

/** A ring where the level changed and a filled dot on the latest report. */
function LevelDot({ cx, cy, payload, last }) {
  const { token } = theme.useToken()
  if (cx == null || cy == null) return null
  if (payload.index === last) return <circle cx={cx} cy={cy} r={4.5} fill={token.colorPrimary} stroke={token.colorBgContainer} strokeWidth={2} />
  if (payload.milestone) return <circle cx={cx} cy={cy} r={4} fill={token.colorBgContainer} stroke={token.colorPrimary} strokeWidth={2} />
  return null
}

function Key({ color, label }) {
  const { token } = theme.useToken()
  return <Flex align="center" gap={token.marginXXS}>
    <span style={{ width: 8, height: 8, borderRadius: 2, background: color }} aria-hidden="true" />
    <Caption>{label}</Caption>
  </Flex>
}

function Section({ title, extra, children }) {
  const { token } = theme.useToken()
  return <Flex vertical gap={token.marginXS} style={{ minWidth: 0, height: '100%' }}>
    <Flex justify="space-between" align="center" gap="small" wrap>
      <Typography.Text strong>{title}</Typography.Text>
      {extra}
    </Flex>
    {children}
  </Flex>
}

function LevelChart({ points, range, ticks }) {
  const { token } = theme.useToken()
  const gradient = useId()
  const tick = { fill: token.colorTextSecondary, fontSize: token.fontSizeSM }
  return <div style={{ height: CHART_HEIGHT }}>
    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
      <AreaChart data={points} margin={{ top: 8, right: 12, bottom: 0, left: -28 }} accessibilityLayer aria-label="Overall CEFR level after each weekly report">
        <defs>
          <linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={token.colorPrimary} stopOpacity={0.24} />
            <stop offset="100%" stopColor={token.colorPrimary} stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <CartesianGrid vertical={false} stroke={token.colorBorderSecondary} />
        <XAxis dataKey="index" tickFormatter={index => points[index]?.label ?? ''} tickLine={false} axisLine={false} tick={tick} minTickGap={24} />
        <YAxis domain={range} ticks={ticks} tickFormatter={tickLabel} tickLine={false} axisLine={false} tick={tick} allowDataOverflow />
        <Tooltip content={<LevelTooltip />} cursor={{ stroke: token.colorBorder, strokeDasharray: '4 4' }} />
        <Area type="monotone" dataKey="value" stroke={token.colorPrimary} strokeWidth={2.5} fill={`url(#${gradient})`} isAnimationActive={false}
          dot={<LevelDot last={points.length - 1} />} activeDot={{ r: 5, fill: token.colorPrimary, stroke: token.colorBgContainer, strokeWidth: 2 }} />
      </AreaChart>
    </ResponsiveContainer>
  </div>
}

/** Change in percent of a level, rounded; null when either report has no evidence. */
const changeOf = row => (row.previous != null && row.latest != null ? Math.round((row.latest - row.previous) * 100) : null)

/** The change for one row, coloured green when up and red when down, on the right of the chart. */
function ChangeTick({ x, y, payload, rows }) {
  const { token } = theme.useToken()
  const change = changeOf(rows.find(row => row.label === payload.value) ?? {})
  const color = change > 0 ? token.colorSuccessText : change < 0 ? token.colorErrorText : token.colorTextTertiary
  return <text x={x} y={y} dy={4} textAnchor="end" fill={color} fontSize={token.fontSizeSM} style={{ fontVariantNumeric: 'tabular-nums' }}>
    {change == null ? '—' : change === 0 ? '±0' : `${change > 0 ? '+' : '−'}${Math.abs(change)}%`}
  </text>
}

/** One row per skill: a grey dot for the previous report, a blue one for the latest, joined by a line. */
function ComparisonChart({ comparison, range, ticks, colors, height }) {
  const { token } = theme.useToken()
  const rows = comparison.rows.map(row => ({ ...row, span: row.previous != null && row.latest != null ? [row.previous, row.latest].sort((a, b) => a - b) : null }))
  const tick = { fill: token.colorTextSecondary, fontSize: token.fontSizeSM }
  return <div style={{ height }}>
    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
      <ComposedChart data={rows} layout="vertical" margin={{ top: 0, right: 0, bottom: 0, left: 0 }}
        accessibilityLayer aria-label="Overall level and each skill in the previous and latest report">
        <CartesianGrid horizontal={false} stroke={token.colorBorderSecondary} />
        <XAxis type="number" domain={range} ticks={ticks} tickFormatter={tickLabel} tickLine={false} axisLine={false} tick={tick} allowDataOverflow />
        <YAxis type="category" dataKey="label" width={84} tickLine={false} axisLine={false} tick={tick} interval={0} />
        <YAxis yAxisId="change" orientation="right" type="category" dataKey="label" width={52} tickLine={false} axisLine={false} interval={0}
          tick={<ChangeTick rows={rows} />} />
        <Tooltip content={<ComparisonTooltip />} cursor={{ fill: token.colorFillTertiary }} />
        <Bar dataKey="span" fill={token.colorBorder} barSize={2} isAnimationActive={false} />
        <Scatter dataKey="previous" name="Previous" fill={colors.previous} shape={<Dot r={4} />} isAnimationActive={false} />
        <Scatter dataKey="latest" name="Latest" fill={colors.latest} shape={<Dot r={5} />} isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  </div>
}

function Dot({ cx, cy, r, fill }) {
  const { token } = theme.useToken()
  if (cx == null || cy == null) return null
  return <circle cx={cx} cy={cy} r={r} fill={fill} stroke={token.colorBgContainer} strokeWidth={1.5} />
}

/** Each change of the shown level, oldest first, as one compact row. */
function Milestones({ reports }) {
  const { token } = theme.useToken()
  const milestones = levelMilestones(reports).reverse()
  return <Flex align="center" gap={token.marginXL} wrap>
    <Flex vertical>
      <Typography.Text strong>Milestones</Typography.Text>
      <Caption>When your shown level changed</Caption>
    </Flex>
    <Flex gap={token.marginLG} wrap role="list" aria-label="Level milestones">
      {milestones.map((item, index) => <Flex key={`${item.code}-${item.date}`} align="flex-start" gap={token.marginXS} role="listitem">
        <Badge color={index === milestones.length - 1 ? token.colorPrimary : token.colorSuccess} />
        <Flex vertical>
          <Typography.Text>{index === 0 ? 'Started at' : 'Reached'} <Typography.Text strong>{item.code} · {item.name}</Typography.Text></Typography.Text>
          <Caption>{formatMemoryDate(item.date)}</Caption>
        </Flex>
      </Flex>)}
    </Flex>
  </Flex>
}

/** The level over time, the last two reports and the level milestones, in one card. */
export default function ProgressCard({ reports }) {
  const { token } = theme.useToken()
  const points = historyPoints(reports).map((point, index, all) => ({ ...point, index, milestone: index === 0 || point.level !== all[index - 1].level }))
  if (!points.length) return null
  const comparison = reportComparison(reports)
  // One level scale for both charts, so a height means the same level in each.
  const range = levelRange([...points.map(point => ({ latest: point.value })), ...(comparison?.rows ?? [])])
  const ticks = Array.from({ length: range[1] - range[0] + 1 }, (_, index) => range[0] + index)
  const colors = { previous: token.colorTextQuaternary, latest: token.colorPrimary }
  return <Card styles={{ body: { padding: token.padding } }}>
    <Row gutter={[token.marginXL, token.margin]}>
      <Col xs={24} xl={comparison ? 10 : 24}>
        <Section title="Level over time" extra={<Caption>{points.length} {points.length === 1 ? 'report' : 'reports'}</Caption>}>
          <LevelChart points={points} range={range} ticks={ticks} />
        </Section>
      </Col>
      {comparison && <Col xs={24} xl={14}>
        <Section title="Last two reports" extra={<Flex gap={token.marginSM} wrap>
          <Key color={colors.previous} label={`Previous · ${formatMemoryDate(comparison.previous.completed_at)}`} />
          <Key color={colors.latest} label={`Latest · ${formatMemoryDate(comparison.latest.completed_at)}`} />
        </Flex>}>
          <ComparisonChart comparison={comparison} range={range} ticks={ticks} colors={colors} height={CHART_HEIGHT} />
        </Section>
      </Col>}
    </Row>
    <Divider style={{ margin: `${token.marginSM}px 0` }} />
    <Milestones reports={reports} />
  </Card>
}
