import { ArrowDownOutlined, ArrowLeftOutlined, ArrowUpOutlined, ReadOutlined, SafetyCertificateOutlined, SoundOutlined } from '@ant-design/icons'
import { Avatar, Badge, Button, Card, Divider, Flex, Progress, Segmented, Spin, Typography, theme } from 'antd'
import { useEffect, useRef, useState } from 'react'
import {
  learnerMessageCount, performanceCadence, metricChange, metricScore, mistakesFor, performanceMetrics,
} from '../../features/sessions/performance'
import Caption from '../Caption'
import MistakeExample from '../MistakeExample'
import { semanticTone } from '../../theme/designSystem'

const metricIcons = { grammar: <SafetyCertificateOutlined />, vocabulary: <ReadOutlined />, fluency: <SoundOutlined /> }

// Compact rows show just the arrow and points in brackets ("(↓17)") so the change fits beside the score.
function ChangeLabel({ change, compact = false }) {
  const { token } = theme.useToken()
  if (!change) return null
  if (change.direction === 'same') return <Caption style={{ whiteSpace: 'nowrap' }}>{compact ? '(±0)' : 'No change'}</Caption>
  const up = change.direction === 'up'
  const arrow = up ? <ArrowUpOutlined /> : <ArrowDownOutlined />
  return <Typography.Text style={{ color: up ? token.colorSuccess : token.colorError, fontSize: token.fontSizeSM, fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' }}>
    {compact ? <>({arrow}{Math.abs(change.delta)})</> : <>{arrow} {up ? '+' : '−'}{Math.abs(change.delta)}</>}
  </Typography.Text>
}

function changeDescription(change) {
  if (!change) return ''
  if (change.direction === 'same') return ', unchanged since the last update'
  return `, ${change.direction} ${Math.abs(change.delta)} points since the last update`
}

function MistakeList({ mistakes }) {
  const { token } = theme.useToken()
  if (!mistakes.length) return <Typography.Text type="secondary">Nothing to fix in these messages. Nice work!</Typography.Text>
  return <Flex vertical gap="small" role="list">
    {mistakes.map((mistake, index) => <Card key={`${mistake.said}-${index}`} size="small" role="listitem" styles={{ body: { padding: token.paddingSM } }}>
      <MistakeExample {...mistake} />
    </Card>)}
  </Flex>
}

// Shown inside the sidebar card, in place of the scores, so the conversation stays visible.
function MetricDetail({ performance, metric, onSelect }) {
  const { token } = theme.useToken()
  const score = metricScore(performance, metric.key)
  const mistakes = mistakesFor(performance, metric.key)
  return <Flex vertical gap="middle" role="region" aria-label={`${metric.title} details`}>
    <Segmented block size="small" value={metric.key} onChange={onSelect} aria-label="Score to show"
      options={performanceMetrics.map(item => ({ value: item.key, label: item.title }))} />
    <Flex vertical gap={token.marginXS}>
      <Flex align="baseline" gap={token.marginXS}>
        <Typography.Text strong style={{ fontSize: token.fontSizeHeading3, lineHeight: 1, fontVariantNumeric: 'tabular-nums' }}>{score ?? '—'}</Typography.Text>
        <Caption>/ 100</Caption>
        <ChangeLabel change={metricChange(performance, metric.key)} />
      </Flex>
      <ScoreBar score={score} tone={metric.tone} />
    </Flex>
    {performance.current.summary && <Typography.Paragraph type="secondary" style={{ margin: 0 }}>{performance.current.summary}</Typography.Paragraph>}
    <Divider titlePlacement="start" plain style={{ margin: 0 }}>
      <Caption>{mistakes.length ? `${mistakes.length} to improve` : 'To improve'}</Caption>
    </Divider>
    <MistakeList mistakes={mistakes} />
  </Flex>
}

function ScoreBar({ score, tone }) {
  const { token } = theme.useToken()
  return <Progress percent={score ?? 0} showInfo={false} size={{ height: 8 }} strokeColor={semanticTone(token, tone).color} railColor={token.colorFillSecondary} aria-hidden="true" style={{ flex: 1, minWidth: 0, margin: 0 }} />
}

// Tinted round icon, name, a bar in the metric's color and the score at the right.
export function MetricLine({ metric, score, trailing }) {
  const { token } = theme.useToken()
  return <Flex align="center" gap={token.marginSM} style={{ width: '100%' }}>
    <Avatar size={token.controlHeight} icon={metricIcons[metric.key]} style={{ ...semanticTone(token, metric.tone), flexShrink: 0, fontSize: token.fontSizeLG }} aria-hidden="true" />
    <Typography.Text style={{ width: 76, flexShrink: 0, textAlign: 'start' }}>{metric.title}</Typography.Text>
    <ScoreBar score={score} tone={metric.tone} />
    <Flex align="center" justify="flex-end" gap={token.marginXXS} style={{ minWidth: 36, flexShrink: 0 }}>{trailing}</Flex>
  </Flex>
}

function PerformancePlaceholder({ learnerCount, failed, every }) {
  const { token } = theme.useToken()
  const done = Math.min(learnerCount, every)
  const scoring = learnerCount >= every && !failed
  const label = failed ? `Couldn't score this time — trying again after your next ${every} messages`
    : scoring ? 'Scoring your recent messages…' : `Keep talking — scores after ${every} messages`
  return <Flex vertical gap="middle" role="status">
    <Flex vertical gap={token.marginSM} aria-hidden="true" className="performance-placeholder">
      {performanceMetrics.map(metric => <MetricLine key={metric.key} metric={metric} score={0} trailing={<Caption>—</Caption>} />)}
    </Flex>
    <Flex vertical gap={token.marginXS}>
      <Flex justify="space-between" align="center" gap="small">
        <Caption>{label}</Caption>
        {scoring ? <Spin size="small" /> : !failed && <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM, fontVariantNumeric: 'tabular-nums', flexShrink: 0 }}>{done} / {every}</Typography.Text>}
      </Flex>
      <Progress percent={done / every * 100} steps={every} showInfo={false} size={{ height: 6 }} strokeColor={token.colorPrimary} railColor={token.colorFillSecondary}
        className="performance-steps" aria-label={`${done} of ${every} messages before the first score`} />
    </Flex>
  </Flex>
}

// Messages counted since the last score; resets to 0 / every whenever a new score arrives.
function NextScoreProgress({ since, failed, every }) {
  const { token } = theme.useToken()
  const done = Math.min(since, every)
  const scoring = since >= every && !failed
  const label = failed ? `Couldn't score this time — trying again after your next ${every} messages`
    : scoring ? 'Scoring your recent messages…' : `Next score after ${every} messages`
  return <Flex vertical gap={token.marginXS} role="status" style={{ marginTop: token.marginSM }}>
    <Flex justify="space-between" align="center" gap="small">
      <Caption>{label}</Caption>
      {scoring ? <Spin size="small" /> : !failed && <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM, fontVariantNumeric: 'tabular-nums', flexShrink: 0 }}>{done} / {every}</Typography.Text>}
    </Flex>
    <Progress percent={done / every * 100} steps={every} showInfo={false} size={{ height: 6 }} strokeColor={token.colorPrimary} railColor={token.colorFillSecondary}
      className="performance-steps" aria-label={`${done} of ${every} messages before the next score`} />
  </Flex>
}

function MetricRow({ metric, score, change, onOpen, buttonRef }) {
  const { token } = theme.useToken()
  return <Button ref={buttonRef} type="text" block className="performance-metric" onClick={onOpen}
    aria-label={`${metric.title}: ${score == null ? 'not enough evidence yet' : `${score} out of 100`}${changeDescription(change)}. Show details.`}
    style={{ height: 'auto', padding: token.paddingXS, marginInline: -token.paddingXS, width: `calc(100% + ${token.paddingXS * 2}px)` }}>
    <MetricLine metric={metric} score={score} trailing={<>
      {score == null
        ? <Caption>—</Caption>
        : <Typography.Text strong style={{ fontVariantNumeric: 'tabular-nums', minWidth: token.controlHeight + token.marginXS, textAlign: 'end' }}>{score}%</Typography.Text>}
      {/* Fixed-width slot keeps every bar the same length, with or without a change. */}
      <span style={{ width: token.controlHeight + token.marginSM, flexShrink: 0, textAlign: 'start' }}><ChangeLabel change={change} compact /></span>
    </>} />
  </Button>
}

export default function PerformancePanel({ performance, cadence, messages, styles, live = false }) {
  const { token } = theme.useToken()
  const { every } = performanceCadence(cadence)
  const [openKey, setOpenKey] = useState(null)
  const openMetric = performance?.current ? performanceMetrics.find(metric => metric.key === openKey) : null
  // Keep keyboard focus on the control that replaced the one just clicked.
  const backRef = useRef(null)
  const rowRefs = useRef({})
  const returnKey = useRef(null)
  const detailOpen = Boolean(openMetric)
  useEffect(() => {
    if (detailOpen) backRef.current?.focus()
    else if (returnKey.current) rowRefs.current[returnKey.current]?.focus()
    returnKey.current = null
  }, [detailOpen])
  // A new conversation starts on the overview, not on a stale detail view.
  if (openKey && !performance?.current) setOpenKey(null)
  function closeDetail() {
    returnKey.current = openKey
    setOpenKey(null)
  }
  const learnerCount = learnerMessageCount(messages)
  // Remember how many messages existed when the latest score arrived.
  const [scoredAt, setScoredAt] = useState({ snapshot: performance?.current ?? null, count: learnerCount })
  if (scoredAt.snapshot !== (performance?.current ?? null)) setScoredAt({ snapshot: performance?.current ?? null, count: learnerCount })
  const since = Math.max(0, learnerCount - scoredAt.count)

  const status = <Badge status={live ? 'processing' : 'default'} color={live ? token.colorSuccess : undefined}
    text={<Typography.Text style={{ color: live ? token.colorSuccess : token.colorTextSecondary, fontSize: token.fontSizeSM }}>{live ? 'Session active' : 'Not listening'}</Typography.Text>} />

  const title = openMetric
    ? <Flex align="center" gap={token.marginXXS}>
      <Button ref={backRef} type="text" size="small" icon={<ArrowLeftOutlined />} onClick={closeDetail} aria-label="Back to all scores"
        style={{ marginInlineStart: -token.paddingXS }} />
      Live Performance
    </Flex>
    : 'Live Performance'

  return <Card title={title} extra={status} styles={styles}>
    {!performance?.current
      ? <PerformancePlaceholder learnerCount={learnerCount} failed={Boolean(performance?.failed)} every={every} />
      : openMetric
        ? <MetricDetail performance={performance} metric={openMetric} onSelect={setOpenKey} />
        : <>
          <Flex vertical gap={2} role="list" aria-label="Session performance scores">
            {performanceMetrics.map(metric => <div role="listitem" key={metric.key}>
              <MetricRow metric={metric} score={metricScore(performance, metric.key)} change={metricChange(performance, metric.key)}
                onOpen={() => setOpenKey(metric.key)} buttonRef={node => { rowRefs.current[metric.key] = node }} />
            </div>)}
          </Flex>
          {performance.failed && <Caption style={{ display: 'block', marginTop: token.marginSM }}>Latest update failed — showing your previous scores</Caption>}
          <NextScoreProgress since={since} failed={Boolean(performance.failed)} every={every} />
        </>}
  </Card>
}
