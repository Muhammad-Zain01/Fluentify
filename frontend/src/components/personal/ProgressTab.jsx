import { Alert, Card, Col, Empty, Flex, Row, Timeline, Typography, theme } from 'antd'
import { useId } from 'react'
import { Area, AreaChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { formatMemoryDate } from '../../features/memory/presentation'
import { CEFR_SCALE, historyPoints, levelMilestones } from '../../features/progress/presentation'
import { chartDimensions } from '../../theme/designSystem'
import Caption from '../Caption'
import PanelHeading from '../overview/PanelHeading'

// The CEFR decimal runs from 1.00 (A1) to 6.99 (C2); each level starts at a whole number.
const LEVEL_TICKS = CEFR_SCALE.map((step, index) => ({ ...step, value: index + 1 }))

function LevelTooltip({ active, payload }) {
  const { token } = theme.useToken()
  if (!active || !payload?.length) return null
  const point = payload[0].payload
  return <Card size="small" role="status" styles={{ body: { padding: `${token.paddingXXS}px ${token.paddingXS}px` } }} style={{ boxShadow: token.boxShadowSecondary }}>
    <Flex vertical>
      <Caption>{point.label}</Caption>
      <Typography.Text strong>{point.level} · {point.value.toFixed(2)}</Typography.Text>
    </Flex>
  </Card>
}

function LevelChart({ points }) {
  const { token } = theme.useToken()
  const gradient = useId()
  return <Card style={{ height: '100%' }}>
    <PanelHeading title="Level over time" description="Your CEFR level after each weekly report. Lines mark where each level starts." />
    <div style={{ height: chartDimensions.plotHeight + 80 }}>
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <AreaChart data={points} margin={{ top: 8, right: 28, bottom: 0, left: -24 }} accessibilityLayer aria-label="CEFR level over time">
          <defs>
            <linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={token.colorPrimary} stopOpacity={0.22} />
              <stop offset="100%" stopColor={token.colorPrimary} stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid vertical={false} stroke={token.colorBorderSecondary} />
          <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: token.colorTextSecondary, fontSize: token.fontSizeSM }} />
          <YAxis domain={[1, 7]} ticks={[1, 2, 3, 4, 5, 6, 7]} tickFormatter={() => ''} tickLine={false} axisLine={false} />
          {LEVEL_TICKS.map(step => <ReferenceLine key={step.code} y={step.value} stroke={token.colorBorder} strokeDasharray="4 4"
            label={{ value: step.code, position: 'right', fill: token.colorTextSecondary, fontSize: token.fontSizeSM }} />)}
          <Tooltip content={<LevelTooltip />} cursor={{ stroke: token.colorBorder }} />
          <Area type="monotone" dataKey="value" stroke={token.colorPrimary} strokeWidth={2} fill={`url(#${gradient})`} isAnimationActive={false}
            dot={points.length < 3 ? { r: 3, fill: token.colorPrimary } : false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  </Card>
}

function Milestones({ reports }) {
  const milestones = levelMilestones(reports)
  return <Card style={{ height: '100%' }}>
    <PanelHeading title="Milestones" description="When your shown level changed." />
    <Timeline items={milestones.map((item, index) => ({
      key: `${item.code}-${item.date}`,
      color: index === 0 ? 'blue' : 'green',
      content: <Flex vertical>
        <Typography.Text strong>{index === milestones.length - 1 ? 'Started at' : 'Reached'} {item.code} · {item.name}</Typography.Text>
        <Caption>{formatMemoryDate(item.date)}</Caption>
      </Flex>,
    }))} />
  </Card>
}

export default function ProgressTab({ reports, error }) {
  const { token } = theme.useToken()
  if (error) return <Alert type="error" showIcon title={error} />
  const points = historyPoints(reports)
  if (!points.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE}
      description={<Caption>Your level history appears here after your first weekly report. Refresh it every few days to see the trend.</Caption>} />
  }
  return <Row gutter={[token.margin, token.margin]}>
    <Col xs={24} xl={16}><LevelChart points={points} /></Col>
    <Col xs={24} xl={8}><Milestones reports={reports} /></Col>
  </Row>
}
