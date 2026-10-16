import { Card, Flex, Grid, Typography, theme } from 'antd'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { formatMemoryDate } from '../../features/memory/presentation'
import { CEFR_SCALE, cefrCode, levelRange, reportComparison } from '../../features/progress/presentation'
import Caption from '../Caption'

const CHART_HEIGHT = 150
const ROW_HEIGHT = 34
const tickLabel = value => CEFR_SCALE[value - 1]?.code ?? ''

function describe(value) {
  return value == null ? 'No evidence' : `${cefrCode(value)} · ${value.toFixed(2)}`
}

function ComparisonTooltip({ active, payload }) {
  const { token } = theme.useToken()
  if (!active || !payload?.length) return null
  const row = payload[0].payload
  const change = row.previous != null && row.latest != null ? Math.round((row.latest - row.previous) * 100) : null
  return <Card size="small" role="status" styles={{ body: { padding: `${token.paddingXXS}px ${token.paddingXS}px` } }} style={{ boxShadow: token.boxShadowSecondary }}>
    <Flex vertical>
      <Typography.Text strong>{row.label}</Typography.Text>
      <Caption>Previous: {describe(row.previous)}</Caption>
      <Caption>Latest: {describe(row.latest)}</Caption>
      {change != null && <Typography.Text style={{
        fontSize: token.fontSizeSM,
        color: change > 0 ? token.colorSuccessText : change < 0 ? token.colorErrorText : token.colorTextSecondary,
      }}>{change === 0 ? 'No change' : `${change > 0 ? '+' : '−'}${Math.abs(change)}% of a level`}</Typography.Text>}
    </Flex>
  </Card>
}

function Key({ color, label }) {
  const { token } = theme.useToken()
  return <Flex align="center" gap={token.marginXXS}>
    <span style={{ width: 8, height: 8, borderRadius: 2, background: color }} aria-hidden="true" />
    <Caption>{label}</Caption>
  </Flex>
}

/** The overall level and each skill in the last two reports; hidden until there are two. */
export default function ReportComparisonChart({ reports }) {
  const { token } = theme.useToken()
  // Phones get horizontal bars: one row per skill instead of six crowded labels.
  const narrow = Grid.useBreakpoint().sm === false
  const comparison = reportComparison(reports)
  if (!comparison) return null
  const colors = { previous: token.colorTextQuaternary, latest: token.colorPrimary }
  const previousDate = formatMemoryDate(comparison.previous.completed_at)
  const latestDate = formatMemoryDate(comparison.latest.completed_at)
  const [low, high] = levelRange(comparison.rows)
  const ticks = Array.from({ length: high - low + 1 }, (_, index) => low + index)
  const tick = { fill: token.colorTextSecondary, fontSize: token.fontSizeSM }
  const levelAxis = { domain: [low, high], ticks, tickFormatter: tickLabel, tickLine: false, axisLine: false, tick, allowDataOverflow: true }
  const labelAxis = { dataKey: 'label', tickLine: false, axisLine: false, interval: 0, tick }
  const radius = narrow ? [0, 3, 3, 0] : [3, 3, 0, 0]
  return <Card styles={{ body: { padding: token.padding } }}>
    <Flex justify="space-between" align="center" gap="small" wrap style={{ marginBottom: token.marginXS }}>
      <Typography.Text strong>Last two reports</Typography.Text>
      <Flex gap={token.marginSM} wrap>
        <Key color={colors.previous} label={`Previous · ${previousDate}`} />
        <Key color={colors.latest} label={`Latest · ${latestDate}`} />
      </Flex>
    </Flex>
    <div style={{ height: narrow ? comparison.rows.length * ROW_HEIGHT : CHART_HEIGHT }}>
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <BarChart data={comparison.rows} layout={narrow ? 'vertical' : 'horizontal'} barGap={2} barCategoryGap="30%"
          margin={narrow ? { top: 0, right: 8, bottom: 0, left: 0 } : { top: 4, right: 0, bottom: 0, left: -28 }}
          accessibilityLayer aria-label={`Overall level and skills: previous report ${previousDate} and latest report ${latestDate}`}>
          <CartesianGrid vertical={narrow} horizontal={!narrow} stroke={token.colorBorderSecondary} />
          {narrow
            ? <>
              <XAxis type="number" {...levelAxis} />
              <YAxis type="category" {...labelAxis} width={84} />
            </>
            : <>
              <XAxis {...labelAxis} />
              <YAxis {...levelAxis} />
            </>}
          <Tooltip content={<ComparisonTooltip />} cursor={{ fill: token.colorFillTertiary }} />
          <Bar dataKey="previous" name="Previous" fill={colors.previous} radius={radius} maxBarSize={narrow ? 10 : 18} />
          <Bar dataKey="latest" name="Latest" fill={colors.latest} radius={radius} maxBarSize={narrow ? 10 : 18} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  </Card>
}
