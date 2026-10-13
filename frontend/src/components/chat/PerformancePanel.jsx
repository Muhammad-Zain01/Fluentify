import { ArrowDownOutlined, ArrowUpOutlined, CheckCircleFilled, CloseCircleFilled, RightOutlined } from '@ant-design/icons'
import { Button, Card, Divider, Flex, Modal, Progress, Spin, Typography, theme } from 'antd'
import { useState } from 'react'
import {
  learnerMessageCount, performanceCadence, metricChange, metricScore, mistakesFor, performanceMetrics,
} from '../../features/sessions/performance'
import Caption from '../Caption'

function ChangeLabel({ change }) {
  const { token } = theme.useToken()
  if (!change) return null
  if (change.direction === 'same') return <Caption>No change</Caption>
  const up = change.direction === 'up'
  return <Typography.Text style={{ color: up ? token.colorSuccess : token.colorError, fontSize: token.fontSizeSM }}>
    {up ? <ArrowUpOutlined /> : <ArrowDownOutlined />} {up ? '+' : '−'}{Math.abs(change.delta)}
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
      <Flex vertical gap={token.marginXS} className="mistake-detail">
        <Flex gap={token.marginXS} align="baseline">
          <CloseCircleFilled style={{ color: token.colorErrorText, flexShrink: 0 }} aria-label="You said" />
          <Typography.Text type="secondary" delete>{mistake.said}</Typography.Text>
        </Flex>
        <Flex gap={token.marginXS} align="baseline">
          <CheckCircleFilled style={{ color: token.colorSuccess, flexShrink: 0 }} aria-label="Better" />
          <Typography.Text strong>{mistake.better}</Typography.Text>
        </Flex>
        {mistake.why && <Caption style={{ paddingInlineStart: token.fontSize + token.marginXS }}>{mistake.why}</Caption>}
      </Flex>
    </Card>)}
  </Flex>
}

function ScoreBar({ score }) {
  const { token } = theme.useToken()
  return <Progress percent={score ?? 0} showInfo={false} size={{ height: 6 }} strokeColor={token.colorPrimary} railColor={token.colorFillSecondary} aria-hidden="true" />
}

function PerformancePlaceholder({ learnerCount, failed, every }) {
  const { token } = theme.useToken()
  const done = Math.min(learnerCount, every)
  const scoring = learnerCount >= every && !failed
  const label = failed ? `Couldn't score this time — trying again after your next ${every} messages`
    : scoring ? 'Scoring your recent messages…' : `Keep talking — scores after ${every} messages`
  return <Flex vertical gap="middle" role="status">
    <Flex vertical gap={token.marginSM} aria-hidden="true" className="performance-placeholder">
      {performanceMetrics.map(metric => <Flex vertical gap={token.marginXXS} key={metric.key}>
        <Flex justify="space-between"><Typography.Text>{metric.title}</Typography.Text><Caption>—</Caption></Flex>
        <ScoreBar score={0} />
      </Flex>)}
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

function MetricRow({ metric, score, change, onOpen }) {
  const { token } = theme.useToken()
  return <Button type="text" block className="performance-metric" onClick={onOpen}
    aria-label={`${metric.title}: ${score == null ? 'not enough evidence yet' : `${score} out of 100`}${changeDescription(change)}. Show details.`}
    style={{ height: 'auto', padding: token.paddingXS, marginInline: -token.paddingXS, width: `calc(100% + ${token.paddingXS * 2}px)` }}>
    <Flex vertical gap={token.marginXXS} style={{ width: '100%' }}>
      <Flex justify="space-between" align="center" gap="small">
        <Typography.Text>{metric.title}</Typography.Text>
        <Flex align="center" gap={token.marginXS}>
          {score == null ? <Caption>Not enough yet</Caption> : <ChangeLabel change={change} />}
          {score != null && <Typography.Text strong style={{ fontVariantNumeric: 'tabular-nums' }}>{score}</Typography.Text>}
          <RightOutlined style={{ color: token.colorTextQuaternary, fontSize: token.fontSizeSM - 2 }} />
        </Flex>
      </Flex>
      <ScoreBar score={score} />
    </Flex>
  </Button>
}

export default function PerformancePanel({ performance, cadence, messages, styles }) {
  const { token } = theme.useToken()
  const { every, window } = performanceCadence(cadence)
  const [openKey, setOpenKey] = useState(null)
  const openMetric = performanceMetrics.find(metric => metric.key === openKey)
  const openScore = openMetric ? metricScore(performance, openMetric.key) : null
  const openChange = openMetric ? metricChange(performance, openMetric.key) : null
  const openMistakes = openMetric ? mistakesFor(performance, openMetric.key) : []
  const learnerCount = learnerMessageCount(messages)

  return <Card title="Performance This Session" styles={styles}>
    {!performance?.current
      ? <PerformancePlaceholder learnerCount={learnerCount} failed={Boolean(performance?.failed)} every={every} />
      : <>
        <Flex vertical gap={token.marginXXS} role="list" aria-label="Session performance scores">
          {performanceMetrics.map(metric => <div role="listitem" key={metric.key}>
            <MetricRow metric={metric} score={metricScore(performance, metric.key)} change={metricChange(performance, metric.key)} onOpen={() => setOpenKey(metric.key)} />
          </div>)}
        </Flex>
        <Caption style={{ display: 'block', marginTop: token.marginSM }}>
          {performance.failed
            ? 'Latest update failed — showing your previous scores'
            : `Based on your last ${window} messages · updates every ${every}`}
        </Caption>
      </>}
    <Modal
      title={openMetric?.title}
      open={Boolean(openMetric)}
      width={480}
      centered
      onCancel={() => setOpenKey(null)}
      footer={<Button onClick={() => setOpenKey(null)}>Close</Button>}
      classNames={{ body: 'performance-modal-body' }}
      styles={{ body: { maxHeight: 'min(60vh, 520px)', overflowY: 'auto', marginInline: -token.paddingXS, paddingInline: token.paddingXS } }}
    >
      {openMetric && <Flex vertical gap="middle">
        <Flex vertical gap={token.marginXS}>
          <Flex align="baseline" gap={token.marginXS}>
            <Typography.Text strong style={{ fontSize: token.fontSizeHeading3, lineHeight: 1, fontVariantNumeric: 'tabular-nums' }}>{openScore ?? '—'}</Typography.Text>
            <Caption>/ 100</Caption>
            <ChangeLabel change={openChange} />
          </Flex>
          <ScoreBar score={openScore} />
        </Flex>
        {performance?.current?.summary && <Typography.Paragraph type="secondary" className="page-title">{performance.current.summary}</Typography.Paragraph>}
        <Divider titlePlacement="start" plain style={{ margin: 0 }}>
          <Caption>{openMistakes.length ? `${openMistakes.length} to improve` : 'To improve'}</Caption>
        </Divider>
        <MistakeList mistakes={openMistakes} />
      </Flex>}
    </Modal>
  </Card>
}
