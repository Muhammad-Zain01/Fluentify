import { SoundOutlined, StopOutlined } from '@ant-design/icons'
import { Button, Card, Flex, Typography, theme } from 'antd'

export default function ChatMessage({ item, chat }) {
  const { token } = theme.useToken()
  const isUser = item.role === 'user'
  const text = item.text || 'Reply interrupted.'

  return <Flex justify={isUser ? 'flex-end' : 'flex-start'} align="flex-start">
    <Flex vertical gap={token.marginXXS} className="chat-message">
      <Card
        size="small"
        variant="borderless"
        styles={{ root: { boxShadow: 'none' }, body: { padding: `${token.paddingXS}px ${token.paddingSM}px`, background: isUser ? token.colorPrimaryBg : token.colorFillAlter, borderRadius: token.borderRadius } }}
      >
        <Typography.Paragraph className="message-text">{text}</Typography.Paragraph>
        {item.incomplete && <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Reply incomplete</Typography.Text>}
      </Card>
      {item.audio?.length > 0 && <Button
        type="text"
        size="small"
        icon={chat.playingId === item.id ? <StopOutlined /> : <SoundOutlined />}
        aria-label={chat.playingId === item.id ? 'Stop audio' : 'Play reply'}
        className="play-reply"
        disabled={chat.busy || chat.voiceStarting || chat.connection === 'connecting'}
        onClick={() => chat.replay(item)}
      >{chat.playingId === item.id ? 'Stop audio' : 'Play reply'}</Button>}
    </Flex>
  </Flex>
}
