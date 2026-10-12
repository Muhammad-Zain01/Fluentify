import { useEffect, useRef, useState } from 'react'
import { AudioMutedOutlined, AudioOutlined } from '@ant-design/icons'
import { Alert, Button, Flex, Input, Progress, Spin, Typography, App as AntApp } from 'antd'
import useVoiceChat from '../../features/voice/useVoiceChat'
import { useCreateSession } from '../../features/sessions/useCreateSession'
import ChatMessage from './ChatMessage'

const statusLabels = {
  ready: 'Type a message or start a voice conversation.',
  listening: 'Listening… speak, then pause to send automatically.',
  transcribing: 'Transcribing your speech…',
  thinking: 'Mira is thinking…',
  speaking: 'Mira is replying… microphone detection is paused.',
  resuming: 'Mira finished. Resuming microphone detection…',
  confirming: 'I heard you. Speak again to continue, or wait to send.',
  muted: 'Microphone muted. Unmute it when you are ready to speak.',
}

export default function PracticeChat({ onBack, sessionId }) {
  const { message } = AntApp.useApp()
  const chat = useVoiceChat(message, sessionId)
  const { creating: creatingSession, error: sessionError, startNewSession } = useCreateSession()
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
    void startNewSession(chat.reset)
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
        {(sessionError || chat.error) && <Alert type="error" showIcon title={sessionError || chat.error} />}
        <Flex align="center" gap="small" role="status" aria-live="polite">
          {(chat.busy || chat.voiceStarting || chat.connection === 'connecting') && <Spin size="small" />}
          <Typography.Text type="secondary">
            {chat.connection === 'connecting' ? 'Connecting…' : chat.voiceStarting
              ? 'Preparing microphone and speech detection…'
              : statusLabels[chat.status] || statusLabels.ready}
          </Typography.Text>
        </Flex>
        {chat.silenceCountdown > 0 && <Flex vertical gap="small" className="speech-confirmation" role="status" aria-live="polite">
          <Flex justify="space-between" align="center" gap="middle">
            <Typography.Text>I heard you. Sending in {Math.ceil(chat.silenceCountdown / 1000)}s.</Typography.Text>
            <Button size="small" onClick={chat.cancelPendingSpeech}>Cancel send</Button>
          </Flex>
          <Progress percent={chat.silenceProgress} showInfo={false} />
          <Typography.Text type="secondary">Speak again to continue this turn.</Typography.Text>
        </Flex>}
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
          <Button type="text" loading={creatingSession} onClick={newConversation}>New conversation</Button>
          <Flex gap="small">
            {chat.recording && <Button
              icon={chat.muted ? <AudioOutlined /> : <AudioMutedOutlined />}
              onClick={chat.toggleMute}
              aria-label={chat.muted ? 'Unmute microphone' : 'Mute microphone'}
            >{chat.muted ? 'Unmute' : 'Mute'}</Button>}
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
