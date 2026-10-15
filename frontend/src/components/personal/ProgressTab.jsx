import { Card, Col, Flex, Row, Timeline, Typography, theme } from 'antd'
import { useId } from 'react'
import { Area, AreaChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { CEFR_LEVELS, cefrLevel, overallScore } from '../../features/personal/cefr'
import { formatMemoryDate } from '../../features/memory/presentation'
import { chartDimensions } from '../../theme/designSystem'
import Caption from '../Caption'
import { PanelHeading } from '../overview/PracticeCharts'
import PreviewTag from './PreviewTag'

function ScoreTooltip({ active, payload }) {
  const { token } = theme.useToken()
  if (!active || !payload?.length) return null
  const point = payload[0].payload
  return <Card size="small" role="status" styles={{ body: { padding: `${token.paddingXXS}px ${token.paddingXS}px` } }} style={{ boxShadow: token.boxShadowSecondary }}>
    <Flex vertical>
      <Caption>{point.label}</Caption>
      <Typography.Text strong>{point.score} / 100 · {point.level}</Typography.Text>
    </Flex>
  </Card>
}

/** Overall score per assessment, with the CEFR band boundaries drawn across the chart. */
function LevelChart({ assessments }) {
  const { token } = theme.useToken()
  const gradient = useId()
  const data = assessments.map(item => {
    const score = Math.round(overallScore(item))
    return { label: formatMemoryDate(item.date), score, level: cefrLevel(score).code }
  })
  return <Card style={{ height: '100%' }}>
    <PanelHeading title="Level over time" description="Your overall score after each assessment. Lines mark where each level starts." action={<PreviewTag />} />
    <div style={{ height: chartDimensions.plotHeight + 80 }}>
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <AreaChart data={data} margin={{ top: 8, right: 24, bottom: 0, left: -16 }} accessibilityLayer aria-label="Overall score over time">
          <defs>
            <linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={token.colorPrimary} stopOpacity={0.22} />
              <stop offset="100%" stopColor={token.colorPrimary} stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid vertical={false} stroke={token.colorBorderSecondary} />
          <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: token.colorTextSecondary, fontSize: token.fontSizeSM }} />
          <YAxis domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tickLine={false} axisLine={false} tick={{ fill: token.colorTextSecondary, fontSize: token.fontSizeSM }} />
          {CEFR_LEVELS.slice(1).map(level => <ReferenceLine key={level.code} y={level.min} stroke={token.colorBorder} strokeDasharray="4 4"
            label={{ value: level.code, position: 'right', fill: token.colorTextSecondary, fontSize: token.fontSizeSM }} />)}
          <Tooltip content={<ScoreTooltip />} cursor={{ stroke: token.colorBorder }} />
          <Area type="monotone" dataKey="score" stroke={token.colorPrimary} strokeWidth={2} fill={`url(#${gradient})`} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  </Card>
}

function Milestones({ milestones, current }) {
  const items = [...milestones].reverse().map(item => ({
    key: item.code,
    color: item.code === current.code ? 'blue' : 'green',
    content: <Flex vertical>
      <Typography.Text strong>Reached {item.code} · {CEFR_LEVELS.find(level => level.code === item.code)?.name}</Typography.Text>
      <Caption>{formatMemoryDate(item.date)}</Caption>
    </Flex>,
  }))
  if (current.next) {
    items.unshift({
      key: 'next', color: 'gray',
      content: <Flex vertical>
        <Typography.Text>Next: {current.next.code} · {current.next.name}</Typography.Text>
        <Caption>{current.pointsToNext} points to go</Caption>
      </Flex>,
    })
  }
  return <Card style={{ height: '100%' }}>
    <PanelHeading title="Milestones" description="When you reached each level." action={<PreviewTag />} />
    <Timeline items={items} />
  </Card>
}

export default function ProgressTab({ assessments, milestones, level }) {
  const { token } = theme.useToken()
  return <Row gutter={[token.margin, token.margin]}>
    <Col xs={24} xl={16}><LevelChart assessments={assessments} /></Col>
    <Col xs={24} xl={8}><Milestones milestones={milestones} current={level} /></Col>
  </Row>
}
