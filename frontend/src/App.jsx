import { useEffect, useRef, useState } from 'react'
import { App as AntApp, Alert, Button, Card, ConfigProvider, Flex, Input, Layout, Spin, Switch, Typography, theme } from 'antd'
import useVoiceChat from './useVoiceChat'

const statusLabels = {
  ready: 'Type a message or record your voice.',
  listening: 'Recording… click Send recording when you’re done.',
  transcribing: 'Transcribing your recording…',
  thinking: 'Mira is thinking…',
  speaking: 'Mira is replying…',
}

function ChatMessage({ item, chat, unavailable }) {
  const { token } = theme.useToken()
  const isUser = item.role === 'user'

  return <Flex justify={isUser ? 'flex-end' : 'flex-start'}>
    <Flex vertical gap="small" className="chat-message">
      <Typography.Text type="secondary">
        {isUser ? 'You' : 'Mira'}{item.voice ? ' · Voice message' : ''}
      </Typography.Text>
      <Card size="small" variant="borderless" styles={{ body: { background: isUser ? token.colorPrimaryBg : token.colorFillQuaternary, borderRadius: token.borderRadiusLG } }}>
        <Typography.Paragraph className="message-text">{item.text}</Typography.Paragraph>
      </Card>
      {item.audio?.length > 0 && <Button
        type="text"
        size="small"
        className="play-reply"
        disabled={unavailable}
        onClick={() => chat.replay(item)}
      >{chat.playingId === item.id ? 'Stop audio' : 'Play reply'}</Button>}
    </Flex>
  </Flex>
}

function Practice() {
  const { message } = AntApp.useApp()
  const chat = useVoiceChat(message)
  const [draft, setDraft] = useState('')
  const bottomRef = useRef(null)
  const unavailable = chat.busy || chat.recording || chat.connection === 'connecting'

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: 'nearest' })
  }, [chat.messages, chat.status])

  async function send() {
    if (await chat.sendText(draft)) setDraft('')
  }

  function newConversation() {
    chat.reset()
    setDraft('')
  }

  return <Layout className="chat-layout">
    <Layout.Content className="chat-content">
      <Flex vertical className="chat-session">
        <Flex vertical gap="large" className="chat-history" role="log" aria-label="Conversation with Mira" aria-live="polite">
          <ChatMessage item={{ role: 'assistant', text: 'Hi, I’m Mira. Tell me about your day, and let’s practice English together.' }} chat={chat} unavailable={unavailable} />
          {chat.messages.map(item => <ChatMessage key={item.id} item={item} chat={chat} unavailable={unavailable} />)}
          <div ref={bottomRef} />
        </Flex>

        <Flex vertical gap="middle" className="chat-composer">
          {chat.error && <Alert type="error" showIcon title={chat.error} />}
          <Flex align="center" gap="small" role="status" aria-live="polite">
            {(chat.busy || chat.connection === 'connecting') && <Spin size="small" />}
            <Typography.Text type="secondary">
              {chat.connection === 'connecting' ? 'Connecting…' : chat.recording
                ? `${statusLabels.listening} ${String(Math.floor(chat.seconds / 60)).padStart(2, '0')}:${String(chat.seconds % 60).padStart(2, '0')} / 01:00`
                : statusLabels[chat.status] || statusLabels.ready}
            </Typography.Text>
          </Flex>
          <Input.TextArea
            value={draft}
            onChange={event => setDraft(event.target.value)}
            placeholder="Write a message…"
            autoSize={{ minRows: 2, maxRows: 5 }}
            maxLength={2000}
            disabled={unavailable}
            aria-label="Your message"
            onKeyDown={event => {
              if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault()
                send()
              }
            }}
          />
          <Flex justify="space-between" align="center" gap="middle" wrap>
            <Flex align="center" gap="middle" wrap>
              <Button type="text" onClick={newConversation}>New conversation</Button>
              <Flex align="center" gap="small">
                <Typography.Text>Voice replies</Typography.Text>
                <Switch size="small" checked={!chat.muted} onChange={value => chat.toggleMuted(!value)} aria-label="Voice replies" />
              </Flex>
            </Flex>
            <Flex gap="small">
              <Button
                danger={chat.recording}
                disabled={chat.busy || chat.connection === 'connecting'}
                onClick={chat.recording ? chat.stopRecording : chat.startRecording}
              >{chat.recording ? 'Send recording' : 'Record'}</Button>
              <Button type="primary" disabled={unavailable || !draft.trim()} onClick={send}>Send</Button>
            </Flex>
          </Flex>
        </Flex>
      </Flex>
    </Layout.Content>
  </Layout>
}

export default function App() {
  return <ConfigProvider><AntApp><Practice /></AntApp></ConfigProvider>
}
