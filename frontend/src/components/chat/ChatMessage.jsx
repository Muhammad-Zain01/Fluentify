import { SoundOutlined, StopOutlined } from '@ant-design/icons'
import { Button, Card, Flex, Typography, theme } from 'antd'
import { Fragment } from 'react'
import Caption from '../Caption'
import TeachingCard from './TeachingCard'
import { chatText } from '../../theme/designSystem'
import { hasCards, visibleParts } from '../../features/voice/replyParts'

function QuotedText({ text, token }) {
  const segments = text.split(/(“[^”]*”|"[^"]*")/g)
  return segments.map((segment, index) => {
    const quoted = /^(“[^”]*”|"[^"]*")$/.test(segment)
    return quoted
      ? <Typography.Text key={index} strong style={{ color: token.colorPrimary, fontSize: 'inherit', lineHeight: 'inherit' }}>{segment}</Typography.Text>
      : <Fragment key={index}>{segment}</Fragment>
  })
}

/** The learner's text with `highlight` (a sentence Mira asked them to fix) marked, when it appears. */
function MarkedText({ text, highlight, token }) {
  const needle = highlight?.trim().replace(/[.!?,;:]+$/, '')
  const at = needle ? text.toLowerCase().indexOf(needle.toLowerCase()) : -1
  if (at < 0) return <QuotedText text={text} token={token} />
  return <>
    {text.slice(0, at)}
    <Typography.Text mark style={{ fontSize: 'inherit', lineHeight: 'inherit' }} aria-label="Sentence to fix">{text.slice(at, at + needle.length)}</Typography.Text>
    {text.slice(at + needle.length)}
  </>
}

export default function ChatMessage({ item, chat, highlight }) {
  const { token } = theme.useToken()
  const isUser = item.role === 'user'
  const isPlaying = chat.playingId === item.id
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
    <Flex vertical gap={token.marginXXS} align={isUser ? 'flex-end' : 'flex-start'} className={isUser ? 'chat-message' : `chat-message chat-message-tutor${parts ? ' chat-message-cards' : ''}`}>
      <Card
        size="small"
        variant="borderless"
        styles={{ root: bubble, body: { padding: isUser ? `${token.paddingSM}px ${token.padding}px` : 0 } }}
      >
        {parts
          ? <Flex vertical gap={token.marginSM}>
            {parts.map((part, index) => part.type === 'text'
              ? <Typography.Paragraph key={index} className="message-text" style={textStyle}><QuotedText text={part.data.text.trim()} token={token} /></Typography.Paragraph>
              : <TeachingCard key={index} card={part} />)}
          </Flex>
          : <Typography.Paragraph className="message-text" style={textStyle}>
            {isUser && highlight ? <MarkedText text={text} highlight={highlight} token={token} /> : <QuotedText text={text} token={token} />}
          </Typography.Paragraph>}
        {item.incomplete && <Caption>Reply incomplete</Caption>}
      </Card>
      {!isUser && (isPlaying || item.audio?.length > 0) && <Button
        type="text"
        size="small"
        icon={isPlaying ? <StopOutlined /> : <SoundOutlined />}
        aria-label={isPlaying ? 'Stop audio' : 'Play reply'}
        className="play-reply"
        disabled={!isPlaying && (chat.busy || chat.voiceStarting || chat.connection === 'connecting')}
        onClick={() => isPlaying ? chat.stopSpeaking(item.id) : chat.replay(item)}
      >{isPlaying ? 'Stop audio' : 'Play reply'}</Button>}
    </Flex>
  </Flex>
}
