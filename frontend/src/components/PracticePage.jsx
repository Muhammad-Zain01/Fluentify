import { useEffect, useRef, useState } from 'react'
import { Alert, Button, Flex, Input, Spin, Typography, App as AntApp } from 'antd'
import useVoiceChat from '../useVoiceChat'
import ChatMessage from './ChatMessage'

const statusLabels = {
  ready: 'Type a message or start a voice conversation.',
  listening: 'Listening… speak, then pause to send automatically.',
  transcribing: 'Transcribing your speech…',
  thinking: 'Mira is thinking…',
  speaking: 'Mira is replying… microphone detection is paused.',
  resuming: 'Mira finished. Resuming microphone detection…',
}

export default function PracticePage({ onBack }) {
  const { message } = AntApp.useApp()
  const chat = useVoiceChat(message)
  const [draft, setDraft] = useState('')
  const bottomRef = useRef(null)
  const unavailable = chat.busy || chat.recording || chat.voiceStarting || chat.connection === 'connecting'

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

  return <Flex vertical className="practice-page">
    <Flex align="center" justify="space-between" gap="middle" className="practice-toolbar chat-column">
      <Button type="text" onClick={onBack}>Back to dashboard</Button>
      <Typography.Text type="secondary">Practice session</Typography.Text>
    </Flex>

    <Flex vertical className="chat-session chat-column">
      <Flex vertical gap="large" className="chat-history" role="log" aria-label="Conversation with Mira" aria-live="polite">
        <ChatMessage item={{ role: 'assistant', text: 'Hi, I’m Mira. Tell me about your day, and let’s practice English together.' }} chat={chat} />
        {chat.messages.map(item => <ChatMessage key={item.id} item={item} chat={chat} />)}
        <div ref={bottomRef} />
      </Flex>

      <Flex vertical gap="middle" className="chat-composer">
        {chat.error && <Alert type="error" showIcon title={chat.error} />}
        <Flex align="center" gap="small" role="status" aria-live="polite">
          {(chat.busy || chat.voiceStarting || chat.connection === 'connecting') && <Spin size="small" />}
          <Typography.Text type="secondary">
            {chat.connection === 'connecting' ? 'Connecting…' : chat.voiceStarting
              ? 'Preparing microphone and speech detection…'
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
          <Button type="text" onClick={newConversation}>New conversation</Button>
          <Flex gap="small">
            <Button
              danger={chat.recording || chat.voiceStarting}
              disabled={!chat.recording && !chat.voiceStarting && (chat.busy || chat.connection === 'connecting')}
              onClick={chat.recording || chat.voiceStarting ? chat.stopConversation : chat.startConversation}
            >{chat.recording || chat.voiceStarting ? 'End conversation' : 'Start conversation'}</Button>
            <Button type="primary" disabled={unavailable || !draft.trim()} onClick={send}>Send</Button>
          </Flex>
        </Flex>
      </Flex>
    </Flex>
  </Flex>
}
