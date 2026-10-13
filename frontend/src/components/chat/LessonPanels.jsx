import { ArrowUpOutlined, SoundOutlined } from '@ant-design/icons'
import { Button, Card, Col, Flex, Modal, Progress, Row, Tag, Tooltip, Typography, theme } from 'antd'
import { useState } from 'react'
import { lessonPreview } from '../../features/sessions/lessonPreview'

export default function LessonPanels() {
  const { token } = theme.useToken()
  const [detail, setDetail] = useState(null)
  const panelStyle = { header: { borderBottom: 0, minHeight: token.controlHeightLG }, title: { whiteSpace: 'normal', overflowWrap: 'anywhere' }, body: { paddingTop: 0, paddingBottom: token.paddingSM } }
  const metrics = [
    { title: 'Speaking', value: 78, improvement: 12, color: token.colorPrimary },
    { title: 'Grammar', value: 82, improvement: 18, color: token.colorSuccess },
    { title: 'Phrase usage', value: 70, improvement: 20, color: token.purple },
    { title: 'Fluency', value: 74, improvement: 9, color: token.colorWarning },
  ]

  return <Flex vertical gap={token.marginSM} className="lesson-panels">
    <Card title="Performance This Session" extra={<Tooltip title="These are example scores, not an assessment of this conversation"><Tag>Preview</Tag></Tooltip>} styles={panelStyle}>
      <Row gutter={[token.marginXS, token.marginSM]} role="list" aria-label="Session performance scores">
        {metrics.map(metric => <Col span={6} key={metric.title} role="listitem">
          <Flex vertical align="center" gap={token.marginXXS}>
            <Progress
              type="circle"
              percent={metric.value}
              size={token.controlHeightLG + token.controlHeightSM / 2}
              strokeWidth={8}
              strokeColor={metric.color}
              railColor={token.colorFillSecondary}
              format={value => <Typography.Text strong style={{ fontSize: token.fontSizeLG }}>{value}</Typography.Text>}
              aria-label={`${metric.title}: ${metric.value} out of 100, up ${metric.improvement}% from last session`}
            />
            <Typography.Text className="performance-label" style={{ fontSize: token.fontSizeSM }}>{metric.title}</Typography.Text>
            <Typography.Text style={{ color: token.colorSuccess, fontSize: token.fontSizeSM }}><ArrowUpOutlined /> {metric.improvement}%</Typography.Text>
          </Flex>
        </Col>)}
      </Row>
      <Typography.Text type="secondary" style={{ display: 'block', textAlign: 'center', marginTop: token.marginSM, fontSize: token.fontSizeSM }}>Score out of 100 · change vs last session</Typography.Text>
    </Card>
    <Card title="Key Vocabulary" extra={<Button type="link" size="small" onClick={() => setDetail('Key vocabulary')}>View all</Button>} styles={panelStyle}>
      <Flex vertical gap="small">
        {lessonPreview.vocabulary.map(item => <Flex key={item.word} gap="small" align="center" className="vocabulary-row">
          <Tooltip title="Vocabulary audio is not connected yet"><Button type="text" shape="circle" size="small" icon={<SoundOutlined />} aria-label={`Vocabulary audio for ${item.word} unavailable`} disabled style={{ color: token.colorPrimary, background: token.colorPrimaryBg }} /></Tooltip>
          <Typography.Text strong className="vocabulary-word">{item.word}</Typography.Text>
          <Typography.Text type="secondary" className="vocabulary-type">{item.type}</Typography.Text>
          <Typography.Text type="secondary" className="vocabulary-definition">{item.meaning}</Typography.Text>
        </Flex>)}
      </Flex>
    </Card>
    <Modal title={detail} open={Boolean(detail)} onCancel={() => setDetail(null)} footer={<Button onClick={() => setDetail(null)}>Close</Button>}>
      <Tag>Preview content</Tag>
      <Typography.Paragraph>These lesson details are sample sidebar data until lesson progress is connected to the backend.</Typography.Paragraph>
      <Typography.Title level={4}>{lessonPreview.title}</Typography.Title>
      {lessonPreview.vocabulary.map(item => <Typography.Paragraph key={item.word}><Typography.Text strong>{item.word}</Typography.Text> — {item.meaning}</Typography.Paragraph>)}
    </Modal>
  </Flex>
}
