import { Button, Card, Flex, Typography, theme } from 'antd'

export default function ChatMessage({ item, chat }) {
  const { token } = theme.useToken()
  const isUser = item.role === 'user'

  return <Flex justify={isUser ? 'flex-end' : 'flex-start'}>
    <Flex vertical gap="small" className="chat-message">
      <Typography.Text type="secondary">
        {isUser ? 'You' : 'Mira'}{item.voice ? ' · Voice message' : ''}
      </Typography.Text>
      <Card
        size="small"
        variant="borderless"
        styles={{ body: { background: isUser ? token.colorPrimaryBg : token.colorFillQuaternary, borderRadius: token.borderRadiusLG } }}
      >
        <Typography.Paragraph className="message-text">
          {item.text || (item.incomplete ? 'Reply interrupted.' : 'Preparing voice reply…')}
        </Typography.Paragraph>
        {item.incomplete && <Typography.Text type="secondary">Reply incomplete</Typography.Text>}
      </Card>
      {item.audio?.length > 0 && <Button
        type="text"
        size="small"
        className="play-reply"
        disabled={chat.busy || chat.voiceStarting || chat.connection === 'connecting'}
        onClick={() => chat.replay(item)}
      >{chat.playingId === item.id ? 'Stop audio' : 'Play reply'}</Button>}
    </Flex>
  </Flex>
}
