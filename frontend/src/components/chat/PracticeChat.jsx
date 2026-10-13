import { useEffect, useRef, useState } from 'react'
import { AudioMutedOutlined, AudioOutlined, CaretRightOutlined, CloseOutlined, CoffeeOutlined, MessageOutlined, PauseOutlined, PhoneFilled, PlusOutlined, SendOutlined, SmileOutlined, SolutionOutlined } from '@ant-design/icons'
import { Alert, Avatar, Button, Card, Empty, Flex, Grid, Input, Progress, Spin, Tooltip, Typography, App as AntApp, theme } from 'antd'
import useVoiceChat from '../../features/voice/useVoiceChat'
import ChatMessage from './ChatMessage'
import LessonPanels from './LessonPanels'
import VoiceWaveform from './VoiceWaveform'
import { chatDimensions, semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'

const statusLabels = {
  ready: 'Type a message or start a voice conversation.',
  listening: 'Listening… speak, then pause to send automatically.',
  speaking: 'Mira is speaking…',
  resuming: 'Your turn — getting the microphone ready…',
  confirming: 'Keep talking to add more, or press Enter to send now.',
  paused: 'Paused — send when you are ready, or keep talking.',
  muted: 'Microphone muted. Tap it to unmute when you are ready.',
}

const conversationStarters = [
  { label: 'Introduce yourself', icon: <SmileOutlined />, text: 'Hi Mira! Can I introduce myself and get feedback on my English?' },
  { label: 'Job interview', icon: <SolutionOutlined />, text: 'Can we practice a job interview? Please ask me the first question.' },
  { label: 'Talk about my day', icon: <CoffeeOutlined />, text: 'I would like to practice talking about my day. Can you ask me about it?' },
]

export default function PracticeChat({ sessionId }) {
  const { message } = AntApp.useApp()
  const { token } = theme.useToken()
  const mobile = Grid.useBreakpoint().sm === false
  const composerSize = mobile ? 'large' : 'middle'
  const composerControlSize = mobile ? token.controlHeightLG : token.controlHeight
  const microphoneSize = mobile ? token.controlHeightLG : chatDimensions.microphone
  const chat = useVoiceChat(message, sessionId)
  const primaryTone = semanticTone(token)
  const [draft, setDraft] = useState('')
  const [showText, setShowText] = useState(false)
  const bottomRef = useRef(null)
  const textInputRef = useRef(null)
  const unavailable = chat.busy || chat.recording || chat.voiceStarting || chat.connection === 'connecting'
  const voiceActive = chat.recording || chat.voiceStarting
  // Empty tutor turns are hidden; the composer loader stands in until the reply text is revealed.
  const visibleMessages = chat.messages.filter(item => item.role !== 'assistant' || item.text || item.incomplete)
  const waitingForReply = ['transcribing', 'thinking'].includes(chat.status) || visibleMessages.length < chat.messages.length
  const speechPending = chat.silenceCountdown > 0 || chat.silencePaused
  // The send countdown is drawn as a ring around the microphone, just outside its active halo.
  const ringSize = microphoneSize + token.paddingXS * 2
  const waveformActive = chat.voiceStarting || (chat.recording && !chat.muted && ['listening', 'confirming'].includes(chat.status))

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: 'nearest' })
  }, [chat.messages, chat.status])

  // Enter sends the heard speech now instead of waiting for the countdown.
  useEffect(() => {
    if (!speechPending) return
    const sendOnEnter = event => {
      if (event.key !== 'Enter' || event.isComposing || event.repeat) return
      if (event.target.closest?.('input, textarea, button, a, [contenteditable="true"]')) return
      event.preventDefault()
      chat.sendPendingSpeechNow()
    }
    window.addEventListener('keydown', sendOnEnter)
    return () => window.removeEventListener('keydown', sendOnEnter)
  }, [speechPending, chat])

  useEffect(() => {
    if (showText) textInputRef.current?.focus({ cursor: 'end', preventScroll: true })
  }, [showText])

  async function send() {
    if (await chat.sendText(draft)) setDraft('')
  }

  function toggleVoice() {
    if (voiceActive) chat.stopConversation()
    else void chat.startConversation()
  }

  return <Flex className="lesson-workspace" style={{ display: 'grid' }}>
    <Flex vertical gap="small" className="lesson-conversation-column">
      <Card className="lesson-chat-card" styles={{ body: { padding: token.paddingSM, height: '100%', display: 'flex', flexDirection: 'column' } }}>
    <Flex vertical className="chat-session">
      <Flex align="center" gap="small" className="chat-header" style={{ paddingBottom: token.paddingSM, marginBottom: token.marginSM, borderBottom: `${token.lineWidth}px solid ${token.colorBorderSecondary}` }}>
        <Avatar size={token.controlHeight} icon={<MessageOutlined />} style={{ color: primaryTone.color, background: primaryTone.background, flexShrink: 0 }} />
        <Flex vertical className="chat-header-text">
          <Typography.Title level={4} className="page-title" style={{ fontSize: token.fontSizeLG }}>Practice session</Typography.Title>
          <Caption>Speak or type with Mira, your English tutor</Caption>
        </Flex>
      </Flex>
      <Flex vertical gap={token.margin} className="chat-history" role="log" aria-label="Conversation with Mira" aria-live="polite">
        {!visibleMessages.length && !waitingForReply && <Empty
          className="chat-empty-state"
          image={<Avatar size={chatDimensions.emptyIcon} icon={<AudioOutlined />} style={{ color: primaryTone.color, background: primaryTone.background, fontSize: token.fontSizeHeading2 }} />}
          styles={{ image: { height: 'auto', marginBottom: token.marginSM } }}
          description={<Flex vertical align="center" gap={token.marginXXS}>
            <Typography.Title level={4} className="page-title" style={{ fontSize: token.fontSizeHeading4 }}>Ready when you are</Typography.Title>
            <Typography.Text type="secondary">Tap the microphone to speak, or pick a topic to start typing.</Typography.Text>
          </Flex>}
        >
          <Flex wrap justify="center" gap="small" role="group" aria-label="Conversation starters">
            {conversationStarters.map(starter => <Button key={starter.label} size="small" shape="round" icon={starter.icon} disabled={unavailable} onClick={() => { void chat.sendText(starter.text) }}>{starter.label}</Button>)}
          </Flex>
        </Empty>}
        {visibleMessages.map(item => <ChatMessage key={item.id} item={item} chat={chat} />)}
        <div ref={bottomRef} />
      </Flex>

      <Flex vertical gap={token.marginXXS} className="chat-composer" style={{ paddingTop: 0 }}>
        {chat.error && <Alert type="error" showIcon title={chat.error} />}
        {chat.durationWarning && <Typography.Text type="warning" role="status">{chat.durationWarning}</Typography.Text>}
        {showText && <Flex align="flex-end" gap={token.marginXS} className="text-message-composer" role="group" aria-label="Message composer" style={{
          padding: `${token.paddingXXS}px ${token.paddingXXS}px ${token.paddingXXS}px ${token.paddingSM}px`,
          background: token.colorBgContainer,
          '--composer-border': `${token.lineWidth}px solid ${token.colorBorder}`,
          borderRadius: composerControlSize / 2 + token.paddingXXS,
          '--composer-focus-border': token.colorPrimary,
          '--composer-focus-ring': `0 0 0 ${token.controlOutlineWidth}px ${token.colorPrimaryBg}`,
        }}>
          <Input.TextArea
          ref={textInputRef}
          id="lesson-message-input"
          variant="borderless"
          size={mobile ? 'large' : 'middle'}
          value={draft}
          onChange={event => setDraft(event.target.value)}
          placeholder="Write a message…"
          autoSize={{ minRows: 1, maxRows: 4 }}
          style={{ fontSize: token.fontSize, flex: 1, minWidth: 0, outline: 'none', paddingInline: 0, paddingBlock: (composerControlSize - token.fontSize * token.lineHeight) / 2 }}
          maxLength={2000}
          disabled={unavailable}
          aria-label="Your message"
          onKeyDown={event => {
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault()
              void send()
            }
          }}
          />
          <Button type={draft.trim() ? 'primary' : 'text'} shape="circle" size={composerSize} icon={<SendOutlined />} aria-label="Send" disabled={unavailable || !draft.trim()} onClick={() => { void send() }} style={{ flexShrink: 0 }} />
        </Flex>}
        {waitingForReply && <Flex justify="center" className="reply-loader">
          <Flex align="center" gap="small" role="status" aria-live="polite" style={{ padding: `${token.paddingXXS}px ${token.paddingSM}px`, background: token.colorPrimaryBg, borderRadius: token.controlHeightLG }}>
            <Spin size="small" />
            <Typography.Text style={{ color: token.colorPrimary, fontSize: token.fontSizeSM }}>Mira is thinking…</Typography.Text>
          </Flex>
        </Flex>}
        <Flex align="center" gap="middle" className="lesson-voice-composer" style={{ display: 'grid', gridTemplateColumns: `${composerControlSize}px minmax(0, 1fr) ${composerControlSize}px`, padding: `${token.paddingXXS}px ${token.paddingSM}px`, border: `${token.lineWidth}px solid ${token.colorBorderSecondary}`, borderRadius: token.controlHeightLG }}>
          <Tooltip title={showText ? 'Hide text input' : 'Type a message'}>
            <Button type="text" shape="circle" size={composerSize} icon={showText ? <CloseOutlined /> : <PlusOutlined />} aria-label={showText ? 'Hide text input' : 'Type a message'} aria-expanded={showText} aria-controls={showText ? 'lesson-message-input' : undefined} onClick={() => setShowText(value => !value)} style={{ background: token.colorFillAlter, flexShrink: 0, fontSize: token.fontSizeHeading4 }} />
          </Tooltip>
          <Flex gap={token.marginXXS} align="center" justify="center" className="voice-waveform-controls">
            {!mobile && <VoiceWaveform active={waveformActive} muted={chat.recording && chat.muted} />}
<Flex align="center" justify="center" className="microphone-ring" style={{ width: ringSize, height: ringSize }}>
              {speechPending && <Progress
                type="circle"
                aria-hidden
                className="microphone-countdown"
                percent={chat.silenceProgress}
                size={ringSize}
                strokeWidth={(token.lineWidthBold * 2 / ringSize) * 100}
                showInfo={false}
                strokeColor={chat.silencePaused ? token.colorTextQuaternary : token.colorPrimary}
                railColor={token.colorFillSecondary}
              />}
              <Tooltip title={chat.recording ? (chat.muted ? 'Unmute' : 'Mute') : voiceActive ? undefined : 'Start conversation'}>
                <Button shape="circle" size={composerSize} type={chat.recording && chat.muted ? 'default' : 'primary'} className="lesson-microphone"
                  icon={chat.recording && chat.muted ? <AudioMutedOutlined /> : <AudioOutlined />}
                  aria-label={chat.recording ? (chat.muted ? 'Unmute microphone' : 'Mute microphone') : 'Start conversation'}
                  aria-pressed={chat.recording ? chat.muted : undefined}
                  loading={chat.voiceStarting}
                  disabled={!voiceActive && (chat.busy || chat.connection === 'connecting')}
                  onClick={chat.recording ? chat.toggleMute : toggleVoice}
                  style={{ width: microphoneSize, height: microphoneSize, minWidth: microphoneSize, flexShrink: 0, fontSize: token.fontSizeHeading3, boxShadow: voiceActive && !chat.muted && !speechPending ? `0 0 0 ${token.paddingXXS}px ${token.colorPrimaryBg}` : undefined }} />
              </Tooltip>
            </Flex>
            {!mobile && <VoiceWaveform active={waveformActive} muted={chat.recording && chat.muted} mirrored />}
          </Flex>
          {voiceActive ? <Tooltip title="End conversation">
            <Button shape="circle" size={composerSize} type="primary" danger icon={<PhoneFilled rotate={225} />} aria-label="End conversation" onClick={chat.stopConversation} style={{ flexShrink: 0 }} />
          </Tooltip> : <span aria-hidden="true" />}
        </Flex>
        <Flex justify="center" align="center" gap="small" wrap>
          {!waitingForReply && <Flex align="center" gap="small" role="status" aria-live="polite">
            {(chat.voiceStarting || chat.connection === 'connecting') && <Spin size="small" />}
            <Caption>{chat.connection === 'connecting' ? 'Connecting…' : chat.voiceStarting ? 'Preparing microphone…' : statusLabels[chat.status] || statusLabels.ready}</Caption>
          </Flex>}
          {speechPending && <Flex gap={token.marginXS} role="group" aria-label="Your message">
            <Button size="small" icon={chat.silencePaused ? <CaretRightOutlined /> : <PauseOutlined />} onClick={chat.silencePaused ? chat.resumePendingSpeech : chat.pausePendingSpeech}>{chat.silencePaused ? 'Resume' : 'Pause'}</Button>
            <Button size="small" type="primary" icon={<SendOutlined />} onClick={chat.sendPendingSpeechNow}>Send now</Button>
            <Button size="small" type="text" onClick={chat.cancelPendingSpeech}>Cancel</Button>
          </Flex>}
        </Flex>
      </Flex>
    </Flex>
      </Card>
    </Flex>
    <LessonPanels activeSeconds={chat.activeSeconds} live={chat.recording} performance={chat.performance} cadence={chat.performanceCadence} messages={chat.messages} />
  </Flex>
}
