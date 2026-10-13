import { ArrowUpOutlined, BookOutlined, CheckCircleFilled, SafetyOutlined, SoundOutlined, BarChartOutlined } from '@ant-design/icons'
import { Avatar, Button, Card, Col, Flex, Modal, Progress, Radio, Row, Statistic, Tag, Tooltip, Typography, theme } from 'antd'
import { useState } from 'react'
import { lessonPreview } from '../../features/sessions/lessonPreview'

export default function LessonPanels({ preview, matches }) {
  const { token } = theme.useToken()
  const [detail, setDetail] = useState(null)
  const used = preview ? 3 : matches.filter(Boolean).length
  const panelStyle = { header: { borderBottom: 0, minHeight: 48 }, title: { whiteSpace: 'normal', overflowWrap: 'anywhere' }, body: { paddingTop: 0, paddingBottom: 20 } }
  const metrics = [
    { title: 'Speaking', value: 78, improvement: 12, icon: <BarChartOutlined />, color: token.colorError, background: token.colorErrorBg },
    { title: 'Grammar', value: 82, improvement: 18, icon: <SafetyOutlined />, color: token.colorSuccess, background: token.colorSuccessBg },
    { title: 'Phrase Usage', value: 70, improvement: 20, icon: <BookOutlined />, color: token.purple, background: token.purple1 },
  ]
  return <Flex vertical gap="middle" className="lesson-panels">
    <Card title="Lesson Progress" extra={<Button type="link" size="small" onClick={() => setDetail('Lesson preview')}>View lesson</Button>} styles={panelStyle} className="lesson-progress">
      <Flex gap="middle" align="center"><Progress percent={used * 20} size={['100%', 18]} showInfo={false} strokeColor={token.colorPrimary} /><Typography.Text strong style={{ fontSize: token.fontSizeLG, whiteSpace: 'nowrap' }}>{used * 20}%</Typography.Text></Flex>
      <Typography.Text type="secondary">{used} of 5 {preview ? 'practice goals completed' : 'target phrases used'}</Typography.Text>
    </Card>
    <Card title="Target Phrases" extra={<Typography.Text type="secondary">{used} of 5 used</Typography.Text>} styles={panelStyle}>
      <Flex vertical gap="middle">
        {lessonPreview.phrases.map((phrase, index) => <Flex key={phrase.text} gap="middle" align="center" className="target-phrase-row">
          {(preview ? index < 3 : matches[index]) ? <CheckCircleFilled style={{ fontSize: 24, color: token.colorSuccess }} /> : <Radio checked={false} disabled aria-label={`${phrase.text} not used`} />}
          <Typography.Text className="target-phrase-name">{phrase.text}</Typography.Text>
          <Typography.Text type="secondary" className="target-phrase-example">{phrase.example}</Typography.Text>
        </Flex>)}
      </Flex>
    </Card>
    <Card title="Key Vocabulary" extra={<Button type="link" size="small" onClick={() => setDetail('Key vocabulary')}>View all</Button>} styles={panelStyle}>
      <Flex vertical gap="small">
        {lessonPreview.vocabulary.map(item => <Flex key={item.word} gap="middle" align="center" className="vocabulary-row">
          <Tooltip title="Vocabulary audio is not connected yet"><Button type="text" shape="circle" size="small" icon={<SoundOutlined />} aria-label={`Vocabulary audio for ${item.word} unavailable`} disabled style={{ color: token.colorPrimary, background: token.colorPrimaryBg }} /></Tooltip>
          <Typography.Text strong className="vocabulary-word">{item.word}</Typography.Text>
          <Typography.Text type="secondary" className="vocabulary-type">{item.type}</Typography.Text>
          <Typography.Text type="secondary" className="vocabulary-definition">{item.meaning}</Typography.Text>
        </Flex>)}
      </Flex>
    </Card>
    <Card title="Performance This Session" extra={<Tooltip title="These are reference-example scores, not an assessment of your conversation"><Tag>Preview</Tag></Tooltip>} styles={panelStyle}>
      <Row gutter={[8, 8]}>
        {metrics.map(metric => <Col xs={12} sm={8} key={metric.title}><Card size="small" styles={{ body: { padding: 10 } }}>
          <Statistic title={<Flex align="center" gap="small"><Avatar size={32} icon={metric.icon} style={{ background: metric.background, color: metric.color, flexShrink: 0 }} /><Typography.Text style={{ fontSize: token.fontSizeSM }}>{metric.title}</Typography.Text></Flex>} value={preview ? metric.value : '—'} suffix={preview ? <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>/ 100</Typography.Text> : null} styles={{ content: { fontSize: token.fontSizeHeading2, fontWeight: token.fontWeightStrong } }} />
          <Flex vertical gap="small" align="center" style={{ marginTop: token.marginSM }}>
            <Typography.Text style={{ color: token.colorSuccess, fontSize: token.fontSizeSM }}>{preview ? <><ArrowUpOutlined /> +{metric.improvement}%</> : 'Not assessed'}</Typography.Text>
            <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{preview ? 'vs last session' : 'No scoring service'}</Typography.Text>
          </Flex>
        </Card></Col>)}
      </Row>
    </Card>
    <Modal title={detail} open={Boolean(detail)} onCancel={() => setDetail(null)} footer={<Button onClick={() => setDetail(null)}>Close</Button>}>
      <Tag>Reference content</Tag>
      <Typography.Paragraph>This is the supplied example lesson, not a connected lesson library or measured assessment.</Typography.Paragraph>
      <Typography.Title level={4}>{lessonPreview.title}</Typography.Title>
      {lessonPreview.vocabulary.map(item => <Typography.Paragraph key={item.word}><Typography.Text strong>{item.word}</Typography.Text> — {item.meaning}</Typography.Paragraph>)}
    </Modal>
  </Flex>
}
