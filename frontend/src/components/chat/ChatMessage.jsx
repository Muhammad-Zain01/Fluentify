import { SoundOutlined, StopOutlined } from '@ant-design/icons'
import { Button, Card, Flex, Typography, theme } from 'antd'
import Caption from '../Caption'
import TeachingCard from './TeachingCard'
import { chatText } from '../../theme/designSystem'
import { hasCards, visibleParts } from '../../features/voice/replyParts'

export default function ChatMessage({ item, chat }) {
  const { token } = theme.useToken()
  const isUser = item.role === 'user'
  const text = item.text || 'Reply interrupted.'
  const textStyle = { ...chatText, color: token.colorText }
  // Replies with visual cards render their parts in reading order; others are plain text.
  const parts = !isUser && hasCards(item.parts) ? visibleParts(item.parts) : null
  // Learner messages sit in a bubble whose bottom-right corner points to their side;
  // Mira's replies are plain text on the page, like a document.
  const bubble = isUser
    ? { background: token.colorPrimaryBg, borderRadius: token.borderRadiusLG, borderEndEndRadius: token.borderRadiusXS, boxShadow: 'none' }
    : { background: 'transparent', boxShadow: 'none' }

  return <Flex justify={isUser ? 'flex-end' : 'flex-start'} align="flex-start">
    <Flex vertical gap={token.marginXXS} align={isUser ? 'flex-end' : 'flex-start'} className={isUser ? 'chat-message' : 'chat-message chat-message-tutor'}>
      <Card
        size="small"
        variant="borderless"
        styles={{ root: bubble, body: { padding: isUser ? `${token.paddingSM}px ${token.padding}px` : 0 } }}
      >
        {parts
          ? <Flex vertical gap={token.marginSM}>
            {parts.map((part, index) => part.type === 'text'
              ? <Typography.Paragraph key={index} className="message-text" style={textStyle}>{part.data.text.trim()}</Typography.Paragraph>
              : <TeachingCard key={index} card={part} />)}
          </Flex>
          : <Typography.Paragraph className="message-text" style={textStyle}>{text}</Typography.Paragraph>}
        {item.incomplete && <Caption>Reply incomplete</Caption>}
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
