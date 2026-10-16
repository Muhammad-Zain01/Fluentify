import { Card, Col, Flex, Row, Typography, theme } from 'antd'
import { useId } from 'react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, LabelList, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { historyPoints, levelChange, levelPosition, reportComparison, zoomedLevelAxis } from '../../features/progress/presentation'
import Caption from '../Caption'

// Both charts share one height so the two columns line up.
const SKILL_ROW_HEIGHT = 34
const LEVEL_CHART_HEIGHT = 5 * SKILL_ROW_HEIGHT

/** "+3 points", "−20 points" or "No change"; an em dash when a report had no evidence. */
function pointsLabel(change, { short = false } = {}) {
  if (change == null) return '—'
  if (change === 0) return short ? '0' : 'No change'
  return `${change > 0 ? '+' : '−'}${Math.abs(change)}${short ? '' : ` ${Math.abs(change) === 1 ? 'point' : 'points'}`}`
}

function changeColor(token, change) {
  return change > 0 ? token.colorSuccessText : change < 0 ? token.colorErrorText : token.colorTextSecondary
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
    <Typography.Text strong>{levelPosition(point.value)}</Typography.Text>
  </ChartTooltip>
}

function SkillTooltip({ active, payload }) {
  const { token } = theme.useToken()
  if (!active || !payload?.length) return null
  const row = payload[0].payload
  return <ChartTooltip>
    <Typography.Text strong>{row.label}</Typography.Text>
    <Caption>{levelPosition(row.previous)} → {levelPosition(row.latest)}</Caption>
    <Typography.Text style={{ fontSize: token.fontSizeSM, color: changeColor(token, row.change) }}>{pointsLabel(row.change)}</Typography.Text>
  </ChartTooltip>
}

function Section({ title, extra, children }) {
  const { token } = theme.useToken()
  return <Flex vertical gap={token.marginLG} style={{ minWidth: 0 }}>
    <Flex justify="space-between" align="baseline" gap="small" wrap>
      <Typography.Text strong>{title}</Typography.Text>
      {extra}
    </Flex>
    {children}
  </Flex>
}

/** "+3 points since the last report · 3 reports": the level itself is on the card above. */
function LevelSummary({ change, count }) {
  const { token } = theme.useToken()
  const reports = `${count} ${count === 1 ? 'report' : 'reports'}`
  if (change == null) return <Caption>First report</Caption>
  return <Flex align="baseline" gap={token.marginXXS} wrap>
    <Caption strong style={{ color: changeColor(token, change) }}>{pointsLabel(change)}</Caption>
    <Caption>since the last report · {reports}</Caption>
  </Flex>
}

/** A line of the overall level, zoomed in on the reports. */
function OverallLevel({ points, change }) {
  const { token } = theme.useToken()
  const gradient = useId()
  const axis = zoomedLevelAxis(points.map(point => point.value))
  const tick = { fill: token.colorTextSecondary, fontSize: token.fontSizeSM }
  return <Section title="Overall level" extra={<LevelSummary change={change} count={points.length} />}>
    <div style={{ height: LEVEL_CHART_HEIGHT }}>
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <AreaChart data={points} margin={{ top: 8, right: 16, bottom: 0, left: 0 }} accessibilityLayer aria-label="Overall level after each weekly report">
          <defs>
            <linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={token.colorPrimary} stopOpacity={0.2} />
              <stop offset="100%" stopColor={token.colorPrimary} stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <CartesianGrid vertical={false} stroke={token.colorBorderSecondary} />
          <XAxis dataKey="label" tickLine={false} axisLine={false} tick={tick} minTickGap={24} interval="preserveStartEnd" tickMargin={8} />
          <YAxis domain={axis.domain} ticks={axis.ticks} tickFormatter={value => levelPosition(value, { compact: true })}
            width={64} tickMargin={8} tickLine={false} axisLine={false} tick={tick} allowDataOverflow />
          <Tooltip content={<LevelTooltip />} cursor={{ stroke: token.colorBorder, strokeDasharray: '4 4' }} />
          <Area type="monotone" dataKey="value" baseValue={axis.domain[0]} stroke={token.colorPrimary} strokeWidth={2} fill={`url(#${gradient})`}
            isAnimationActive={false} dot={{ r: 3, fill: token.colorPrimary, strokeWidth: 0 }}
            activeDot={{ r: 5, fill: token.colorPrimary, stroke: token.colorBgContainer, strokeWidth: 2 }} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  </Section>
}

/** The change's value at the outer end of its bar: right of a gain, left of a drop. */
function ChangeValue({ x, y, width, height, value }) {
  const { token } = theme.useToken()
  if (x == null || y == null || value == null) return null
  const gain = value >= 0
  return <text x={gain ? Math.max(x, x + width) + 6 : Math.min(x, x + width) - 6} y={y + height / 2} dy={4} textAnchor={gain ? 'start' : 'end'}
    fill={changeColor(token, value)} fontSize={token.fontSizeSM} fontWeight={token.fontWeightStrong}>
    {pointsLabel(value, { short: true })}
  </text>
}

/** One bar per skill from a zero line: green to the right for a gain, red to the left for a drop. */
function SkillChanges({ comparison, previousLabel }) {
  const { token } = theme.useToken()
  const rows = comparison.rows
    .filter(row => row.key !== 'overall')
    .map(row => ({ ...row, change: levelChange(row.previous, row.latest) }))
  // Room beyond the longest bar for its value label.
  const limit = Math.ceil(Math.max(10, ...rows.map(row => Math.abs(row.change ?? 0))) * 1.35)
  return <Section title="Skills since the last report" extra={<Caption>vs {previousLabel} · 100 points = one level</Caption>}>
    <div style={{ height: rows.length * SKILL_ROW_HEIGHT }}>
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 0, bottom: 0, left: 0 }} barCategoryGap={10}
          accessibilityLayer aria-label="Change in each skill since the previous report">
          <XAxis type="number" domain={[-limit, limit]} hide />
          <YAxis type="category" dataKey="label" width={96} tickMargin={8} tickLine={false} axisLine={false} interval={0}
            tick={{ fill: token.colorText, fontSize: token.fontSizeSM }} />
          <Tooltip content={<SkillTooltip />} cursor={{ fill: token.colorFillTertiary }} />
          <ReferenceLine x={0} stroke={token.colorBorder} />
          <Bar dataKey="change" radius={2} isAnimationActive={false}>
            {rows.map(row => <Cell key={row.key} fill={row.change > 0 ? token.colorSuccess : row.change < 0 ? token.colorError : token.colorBorder} />)}
            <LabelList dataKey="change" content={<ChangeValue />} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  </Section>
}

/** The overall level over time and how each skill moved since the last report. */
export default function ProgressCard({ reports }) {
  const { token } = theme.useToken()
  const points = historyPoints(reports)
  if (!points.length) return null
  const comparison = reportComparison(reports)
  const overallChange = comparison ? levelChange(comparison.previous.level.value, comparison.latest.level.value) : null
  return <Card styles={{ body: { padding: token.paddingLG } }}>
    <Row gutter={[token.marginXXL, token.marginXL]}>
      <Col xs={24} xl={comparison ? 12 : 24}><OverallLevel points={points} change={overallChange} /></Col>
      {comparison && <Col xs={24} xl={12}>
        {/* The previous report is the second-to-last point: both come from the scored reports. */}
        <SkillChanges comparison={comparison} previousLabel={points.at(-2)?.label} />
      </Col>}
    </Row>
  </Card>
}
