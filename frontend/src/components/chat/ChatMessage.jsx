import { AudioOutlined, RobotOutlined, SoundOutlined, StopOutlined, UserOutlined } from '@ant-design/icons'
import { Avatar, Button, Card, Flex, Tag, Typography, theme } from 'antd'
import { ReferenceAvatar } from './ReferenceAssets'
import { lessonPreview } from '../../features/sessions/lessonPreview'

export default function ChatMessage({ item, chat, preview = false }) {
  const { token } = theme.useToken()
  const isUser = item.role === 'user'
  const avatar = preview ? <ReferenceAvatar robot={!isUser} /> : <Avatar size={48} icon={isUser ? <UserOutlined /> : <RobotOutlined />} style={{ flexShrink: 0, background: token.colorPrimaryBg, color: token.colorPrimary }} />
  const phrasePattern = new RegExp(`(${lessonPreview.phrases.map(phrase => phrase.text).join('|')})`, 'gi')
  const rawText = item.text || (item.incomplete ? 'Reply interrupted.' : 'Preparing voice reply…')
  const text = preview ? rawText.replaceAll('\n\n', '\n') : rawText

  return <Flex justify={isUser ? 'flex-end' : 'flex-start'} align="flex-start" gap="middle">
    {!isUser && avatar}
    <Flex vertical gap={token.marginXXS} className="chat-message">
      <Flex gap="small" align="center" justify={isUser ? 'flex-end' : 'flex-start'}>
        <Typography.Text strong style={{ fontSize: token.fontSizeSM }}>{isUser ? 'You' : preview ? 'Lingua Coach' : 'Mira'}</Typography.Text>
        {preview && <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{item.time}</Typography.Text>}
        {item.voice && <Tag icon={<AudioOutlined />}>Voice message</Tag>}
      </Flex>
      <Card
        size="small"
        variant="borderless"
        styles={{ root: { boxShadow: 'none' }, body: { padding: `${token.paddingXS}px ${token.padding}px`, background: isUser ? token.colorPrimaryBg : token.colorFillAlter, borderRadius: token.borderRadiusLG } }}
      >
        <Typography.Paragraph className="message-text">
          {text.split(phrasePattern).map((part, index) => index % 2 ? <Typography.Text key={index} strong style={{ color: token.colorPrimary }}>{part}</Typography.Text> : part)}
        </Typography.Paragraph>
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
    {isUser && avatar}
  </Flex>
}
