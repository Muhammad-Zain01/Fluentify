import { SoundOutlined } from '@ant-design/icons'
import { Button, Card, Flex, Modal, Tag, Tooltip, Typography, theme } from 'antd'
import { useState } from 'react'
import { lessonPreview } from '../../features/sessions/lessonPreview'
import PerformancePanel from './PerformancePanel'

export default function LessonPanels({ performance, cadence, messages }) {
  const { token } = theme.useToken()
  const [detail, setDetail] = useState(null)
  const panelStyle = { header: { borderBottom: 0, minHeight: token.controlHeightLG }, title: { whiteSpace: 'normal', overflowWrap: 'anywhere' }, body: { paddingTop: 0, paddingBottom: token.paddingSM } }

  return <Flex vertical gap={token.marginSM} className="lesson-panels">
    <PerformancePanel performance={performance} cadence={cadence} messages={messages} styles={panelStyle} />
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
