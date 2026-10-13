import { ArrowDownOutlined, ArrowUpOutlined } from '@ant-design/icons'
import { Button, Card, Col, Flex, Modal, Progress, Row, Spin, Typography, theme } from 'antd'
import { useState } from 'react'
import {
  learnerMessageCount, performanceCadence, metricChange, metricScore, mistakesFor, performanceMetrics,
} from '../../features/sessions/performance'
import { semanticTone } from '../../theme/designSystem'

function ChangeLabel({ change }) {
  const { token } = theme.useToken()
  if (!change) return null
  if (change.direction === 'same') return <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>No change</Typography.Text>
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
  if (!mistakes.length) return <Typography.Text type="secondary">No mistakes found in this window.</Typography.Text>
  return <Flex vertical gap="small">
    {mistakes.map((mistake, index) => <Card key={`${mistake.said}-${index}`} size="small" styles={{ body: { padding: token.paddingSM } }}>
      <Flex vertical gap={token.marginXXS} className="mistake-detail">
        <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>You said</Typography.Text>
        <Typography.Text delete>{mistake.said}</Typography.Text>
        <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM, marginTop: token.marginXXS }}>Better</Typography.Text>
        <Typography.Text strong style={{ color: token.colorSuccess }}>{mistake.better}</Typography.Text>
        <Typography.Text type="secondary" style={{ marginTop: token.marginXXS }}>{mistake.why}</Typography.Text>
      </Flex>
    </Card>)}
  </Flex>
}

function PerformancePlaceholder({ learnerCount, ringSize, failed, every }) {
  const { token } = theme.useToken()
  const done = Math.min(learnerCount, every)
  const scoring = learnerCount >= every && !failed
  const label = failed ? `Couldn't score this time — trying again after your next ${every} messages`
    : scoring ? 'Scoring your recent messages…' : `Keep talking — scores after ${every} messages`
  return <Flex vertical gap="middle" role="status">
    <Row gutter={[token.marginXS, token.marginSM]} aria-hidden="true" className="performance-placeholder">
      {performanceMetrics.map(metric => <Col span={8} key={metric.key}>
        <Flex vertical align="center" gap={token.marginXXS}>
          <Progress type="circle" percent={0} size={ringSize} strokeWidth={8} railColor={token.colorFillSecondary}
            format={() => <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>—</Typography.Text>} />
          <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{metric.title}</Typography.Text>
        </Flex>
      </Col>)}
    </Row>
    <Flex vertical gap={token.marginXS}>
      <Flex justify="space-between" align="center" gap="small">
        <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{label}</Typography.Text>
        {scoring ? <Spin size="small" /> : !failed && <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM, fontVariantNumeric: 'tabular-nums', flexShrink: 0 }}>{done} / {every}</Typography.Text>}
      </Flex>
      <Progress percent={done / every * 100} steps={every} showInfo={false} size={{ height: 6 }} strokeColor={token.colorPrimary} railColor={token.colorFillSecondary}
        className="performance-steps" aria-label={`${done} of ${every} messages before the first score`} />
    </Flex>
  </Flex>
}

export default function PerformancePanel({ performance, cadence, messages, styles }) {
  const { token } = theme.useToken()
  const { every, window } = performanceCadence(cadence)
  const [openKey, setOpenKey] = useState(null)
  const ringSize = token.controlHeightLG + token.controlHeightSM / 2
  const openMetric = performanceMetrics.find(metric => metric.key === openKey)
  const learnerCount = learnerMessageCount(messages)

  return <Card title="Performance This Session" styles={styles}>
    {!performance?.current
      ? <PerformancePlaceholder learnerCount={learnerCount} ringSize={ringSize} failed={Boolean(performance?.failed)} every={every} />
      : <>
        <Row gutter={[token.marginXS, token.marginSM]} role="list" aria-label="Session performance scores">
          {performanceMetrics.map(metric => {
            const score = metricScore(performance, metric.key)
            const change = metricChange(performance, metric.key)
            const tone = semanticTone(token, metric.tone)
            return <Col span={8} key={metric.key} role="listitem">
              <Button type="text" block className="performance-metric" onClick={() => setOpenKey(metric.key)}
                aria-label={`${metric.title}: ${score == null ? 'not enough evidence yet' : `${score} out of 100`}${changeDescription(change)}. Show details.`}
                style={{ height: 'auto', padding: token.paddingXXS }}>
                <Flex vertical align="center" gap={token.marginXXS}>
                  <Progress type="circle" percent={score ?? 0} size={ringSize} strokeWidth={8}
                    strokeColor={tone.color} railColor={token.colorFillSecondary}
                    format={() => <Typography.Text strong style={{ fontSize: score == null ? token.fontSizeSM : token.fontSizeLG }}>{score ?? '—'}</Typography.Text>} />
                  <Typography.Text className="performance-label" style={{ fontSize: token.fontSizeSM }}>{metric.title}</Typography.Text>
                  {score == null
                    ? <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Not enough yet</Typography.Text>
                    : <ChangeLabel change={change} />}
                </Flex>
              </Button>
            </Col>
          })}
        </Row>
        <Typography.Text type="secondary" style={{ display: 'block', textAlign: 'center', marginTop: token.marginSM, fontSize: token.fontSizeSM }}>
          {performance.failed
            ? 'Latest update failed — showing your previous scores'
            : `Last ${window} messages · updates every ${every} of yours · tap a score for details`}
        </Typography.Text>
      </>}
    <Modal
      title={openMetric && `${openMetric.title} · ${metricScore(performance, openMetric.key) ?? '—'} / 100`}
      open={Boolean(openMetric)}
      onCancel={() => setOpenKey(null)}
      footer={<Button onClick={() => setOpenKey(null)}>Close</Button>}
    >
      {openMetric && <Flex vertical gap="middle">
        {performance?.current?.summary && <Typography.Paragraph type="secondary" className="page-title">{performance.current.summary}</Typography.Paragraph>}
        <MistakeList mistakes={mistakesFor(performance, openMetric.key)} />
      </Flex>}
    </Modal>
  </Card>
}
