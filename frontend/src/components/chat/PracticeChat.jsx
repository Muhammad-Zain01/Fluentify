import { useEffect, useRef, useState } from 'react'
import { AudioMutedOutlined, AudioOutlined, CaretRightOutlined, CloseOutlined, CoffeeOutlined, MessageOutlined, PauseOutlined, PhoneFilled, ReloadOutlined, SendOutlined, SmileOutlined, SolutionOutlined } from '@ant-design/icons'
import { Alert, Avatar, Button, Card, Empty, Flex, Grid, Input, Progress, Skeleton, Spin, Tooltip, Typography, App as AntApp, theme } from 'antd'
import { sessionTitle } from '../../features/sessions/presentation'
import { useSessionTitle } from '../../features/sessions/useSessionTitle'
import { useSessionAudio } from '../../features/settings/useSessionAudio'
import useVoiceChat from '../../features/voice/useVoiceChat'
import ComposerMenu from './ComposerMenu'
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
  confirming: 'Keep talking to add more.',
  paused: 'Paused — send when you are ready, or keep talking.',
  queued: 'Got it — your message will be sent after Mira replies.',
  muted: 'Microphone muted. Tap it to unmute when you are ready.',
}

const conversationStarters = [
  { label: 'Introduce yourself', icon: <SmileOutlined />, text: 'Hi Mira! Can I introduce myself and get feedback on my English?' },
  { label: 'Job interview', icon: <SolutionOutlined />, text: 'Can we practice a job interview? Please ask me the first question.' },
  { label: 'Talk about my day', icon: <CoffeeOutlined />, text: 'I would like to practice talking about my day. Can you ask me about it?' },
]

const defaultEmptyCopy = { title: 'Ready when you are', description: 'Tap the microphone to speak, or pick a topic to start typing.' }

// Lessons reuse the chat with their own header, starters, quick actions and side panels.
export default function PracticeChat({ sessionId, renderHeader, starters = conversationStarters, emptyCopy = defaultEmptyCopy, renderToolbar, renderPanels, highlight }) {
  const { message } = AntApp.useApp()
  const { token } = theme.useToken()
  const mobile = Grid.useBreakpoint().sm === false
  const composerSize = mobile ? 'large' : 'middle'
  const composerControlSize = mobile ? token.controlHeightLG : token.controlHeight
  const microphoneSize = mobile ? token.controlHeightLG : chatDimensions.microphone
  const [audio, updateAudio] = useSessionAudio()
  const chat = useVoiceChat(message, sessionId, audio)
  const titled = useSessionTitle(sessionId, chat.generatedTitle, message)
  const titleBusy = titled.loading || titled.renaming || titled.regenerating
  const primaryTone = semanticTone(token)
  const [draft, setDraft] = useState('')
  const [showText, setShowText] = useState(false)
  const [now, setNow] = useState(Date.now)
  const bottomRef = useRef(null)
  const textInputRef = useRef(null)
  const unavailable = chat.busy || chat.recording || chat.voiceStarting || chat.connection === 'connecting'
  const voiceActive = chat.recording || chat.voiceStarting
  // Empty tutor turns are hidden; the composer loader stands in until the reply text is revealed.
  const visibleMessages = chat.messages.filter(item => item.role !== 'assistant' || item.text || item.incomplete)
  // A lesson marks the sentence its open clue quotes, in the learner's latest message that contains it.
  const highlightText = highlight?.(chat) || null
  const highlightId = highlightText ? visibleMessages.findLast(item => item.role === 'user'
    && item.text?.toLowerCase().includes(highlightText.trim().replace(/[.!?,;:]+$/, '').toLowerCase()))?.id : null
  const waitingForReply = ['transcribing', 'thinking', 'queued'].includes(chat.status) || visibleMessages.length < chat.messages.length
  const speechPending = chat.silenceCountdown > 0 || chat.silencePaused
  // A live microphone switches only while listening, never mid-reply or with speech waiting to send.
  const microphoneLocked = chat.voiceStarting || (chat.recording && (chat.busy || speechPending))
  const composerMenuStyle = { background: token.colorFillAlter, flexShrink: 0, fontSize: token.fontSizeHeading4 }

  async function chooseMicrophone(microphone, label = 'the selected microphone') {
    updateAudio({ microphone })
    if (await chat.switchMicrophone(microphone)) message.success(`Now listening with ${label}`)
  }

  function chooseSpeed(speechSpeed) {
    updateAudio({ speechSpeed })
    message.success(`Tutor speed set to ${speechSpeed}× — it applies from the next reply.`)
  }
  // The send countdown is drawn as a ring around the microphone, just outside its active halo.
  const ringSize = microphoneSize + token.paddingXS * 2
  // From sending a message until Mira's reply ends (and through the echo tail) the microphone
  // ignores input; show it as muted. Not the learner's own mute: it lifts by itself.
  const tutorHoldsMic = chat.recording && !chat.muted && (chat.micHeld || ['speaking', 'resuming'].includes(chat.status))
  const micShownMuted = chat.recording && (chat.muted || tutorHoldsMic)
  const waveformActive = chat.voiceStarting || (chat.recording && !chat.muted && ['listening', 'confirming'].includes(chat.status))
  // Visible key hint for the pending-speech buttons; touch screens have no keyboard to show it for.
  const shortcutHint = key => !mobile && <Typography.Text keyboard aria-hidden style={{ color: 'inherit', fontSize: token.fontSizeSM }}>{key}</Typography.Text>

  // How long the learner has been speaking the current message; hidden between messages.
  useEffect(() => {
    if (!chat.turnStartedAt) return undefined
    const timer = setInterval(() => setNow(Date.now()), 250)
    return () => clearInterval(timer)
  }, [chat.turnStartedAt])
  const elapsed = chat.turnStartedAt ? Math.max(0, Math.floor((now - chat.turnStartedAt) / 1000)) : 0
  const elapsedLabel = `${String(Math.floor(elapsed / 60)).padStart(2, '0')}:${String(elapsed % 60).padStart(2, '0')}`

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: 'nearest' })
  }, [chat.messages, chat.status])

  // S sends the heard speech now, P pauses or resumes the countdown, Escape cancels it.
  // Focused buttons still get them: clicking the microphone leaves focus there for the whole session.
  useEffect(() => {
    if (!speechPending) return
    const shortcuts = event => {
      if (event.isComposing || event.repeat || event.metaKey || event.ctrlKey || event.altKey) return
      if (event.target.closest?.('input, textarea, select, [contenteditable="true"], [role="menu"], [role="dialog"]')) return
      const key = event.key.toLowerCase()
      if (key === 's') chat.sendPendingSpeechNow()
      else if (key === 'p') (chat.silencePaused ? chat.resumePendingSpeech : chat.pausePendingSpeech)()
      else if (key === 'escape') chat.cancelPendingSpeech()
      else return
      event.preventDefault()
    }
    window.addEventListener('keydown', shortcuts)
    return () => window.removeEventListener('keydown', shortcuts)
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
        {renderHeader ? renderHeader(chat) : <>
        <Avatar size={token.controlHeight} icon={<MessageOutlined />} style={{ color: primaryTone.color, background: primaryTone.background, flexShrink: 0 }} />
        <Flex vertical className="chat-header-text" style={{ flex: 1 }}>
          {titled.loading
            ? <Skeleton.Input active size="small" aria-label="Loading title" />
            : <Typography.Title level={4} className="page-title" style={{ fontSize: token.fontSizeLG }} editable={titleBusy ? false : {
              text: titled.title ?? '', maxLength: 80, tooltip: 'Rename', onChange: titled.rename,
            }}>{sessionTitle(titled)}</Typography.Title>}
          <Caption ellipsis={{ tooltip: titled.summary }}>{titled.summary || 'Speak or type with Mira, your English tutor'}</Caption>
        </Flex>
        <Tooltip title="Generate a new title from this conversation">
          <Button type="text" shape="circle" icon={<ReloadOutlined />} aria-label="Regenerate title" loading={titled.regenerating}
            disabled={titled.loading || titled.renaming || !chat.messages.some(item => item.role === 'user')} onClick={titled.regenerate} />
        </Tooltip>
        </>}
      </Flex>
      <Flex vertical gap={token.margin} className="chat-history" role="log" aria-label="Conversation with Mira" aria-live="polite">
        {!visibleMessages.length && !waitingForReply && <Empty
          className="chat-empty-state"
          image={<Avatar size={chatDimensions.emptyIcon} icon={<AudioOutlined />} style={{ color: primaryTone.color, background: primaryTone.background, fontSize: token.fontSizeHeading2 }} />}
          styles={{ image: { height: 'auto', marginBottom: token.marginSM } }}
          description={<Flex vertical align="center" gap={token.marginXXS}>
            <Typography.Title level={4} className="page-title" style={{ fontSize: token.fontSizeHeading4 }}>{emptyCopy.title}</Typography.Title>
            <Typography.Text type="secondary">{emptyCopy.description}</Typography.Text>
          </Flex>}
        >
          <Flex wrap justify="center" gap="small" role="group" aria-label="Conversation starters">
            {starters.map(starter => <Button key={starter.label} size="small" shape="round" type={starter.primary ? 'primary' : 'default'} icon={starter.icon} disabled={unavailable} onClick={() => { void chat.sendText(starter.text) }}>{starter.label}</Button>)}
          </Flex>
        </Empty>}
        {visibleMessages.map(item => <ChatMessage key={item.id} item={item} chat={chat} highlight={item.id === highlightId ? highlightText : null} />)}
        <div ref={bottomRef} />
      </Flex>

      <Flex vertical gap={token.marginXXS} className="chat-composer" style={{ paddingTop: 0 }}>
        {renderToolbar && visibleMessages.length > 0 && renderToolbar({ chat, unavailable })}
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
        {chat.turnStartedAt && <Flex justify="center" role="timer" aria-label={`Speaking time ${elapsedLabel}`}>
          <Typography.Text type="secondary" style={{ fontVariantNumeric: 'tabular-nums', fontSize: token.fontSizeLG }}>{elapsedLabel}</Typography.Text>
        </Flex>}
        <Flex align="center" gap="middle" className="lesson-voice-composer" style={{ display: 'grid', gridTemplateColumns: `${composerControlSize}px minmax(0, 1fr) ${composerControlSize}px`, padding: `${token.paddingXXS}px ${token.paddingSM}px`, border: `${token.lineWidth}px solid ${token.colorBorderSecondary}`, borderRadius: token.controlHeightLG }}>
          {showText ? <Tooltip title="Hide text input">
            <Button type="text" shape="circle" size={composerSize} icon={<CloseOutlined />} aria-label="Hide text input" aria-expanded aria-controls="lesson-message-input" onClick={() => setShowText(false)} style={composerMenuStyle} />
          </Tooltip> : <ComposerMenu audio={audio} microphoneLocked={microphoneLocked} onType={() => setShowText(true)}
            micLive={chat.recording && !chat.muted} getMicLevel={chat.getMicLevel}
            onMicrophone={chooseMicrophone} onSpeed={chooseSpeed} onGain={micGain => updateAudio({ micGain })} buttonProps={{ size: composerSize, style: composerMenuStyle }} />}
          <Flex gap={token.marginXXS} align="center" justify="center" className="voice-waveform-controls">
            {!mobile && <VoiceWaveform active={waveformActive} muted={micShownMuted} />}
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
              <Tooltip title={chat.recording ? (chat.muted ? 'Unmute' : tutorHoldsMic ? 'Muted while Mira replies' : 'Mute') : voiceActive ? undefined : 'Start conversation'}>
                <Button shape="circle" size={composerSize} type={micShownMuted ? 'default' : 'primary'} className="lesson-microphone"
                  icon={micShownMuted ? <AudioMutedOutlined /> : <AudioOutlined />}
                  aria-label={chat.recording ? (chat.muted ? 'Unmute microphone' : tutorHoldsMic ? 'Microphone muted while Mira replies. Mute microphone' : 'Mute microphone') : 'Start conversation'}
                  aria-pressed={chat.recording ? chat.muted : undefined}
                  loading={chat.voiceStarting}
                  disabled={!voiceActive && (chat.busy || chat.connection === 'connecting')}
                  onClick={chat.recording ? chat.toggleMute : toggleVoice}
                  style={{ width: microphoneSize, height: microphoneSize, minWidth: microphoneSize, flexShrink: 0, fontSize: token.fontSizeHeading3, boxShadow: voiceActive && !micShownMuted && !speechPending ? `0 0 0 ${token.paddingXXS}px ${token.colorPrimaryBg}` : undefined }} />
              </Tooltip>
            </Flex>
            {!mobile && <VoiceWaveform active={waveformActive} muted={micShownMuted} mirrored />}
          </Flex>
          {voiceActive ? <Tooltip title="End conversation">
            <Button shape="circle" size={composerSize} type="primary" danger icon={<PhoneFilled rotate={225} />} aria-label="End conversation" onClick={chat.stopConversation} style={{ flexShrink: 0 }} />
          </Tooltip> : <span aria-hidden="true" />}
        </Flex>
        <Flex justify="center" align="center" gap="small" wrap>
          {!waitingForReply && <Flex align="center" gap="small" role="status" aria-live="polite">
            {(chat.voiceStarting || chat.connection === 'connecting') && <Spin size="small" />}
            <Caption>{chat.connection === 'connecting' ? 'Connecting…' : chat.voiceStarting ? 'Preparing microphone…'
              : tutorHoldsMic ? 'Muted while Mira replies — back on when she finishes.' : statusLabels[chat.status] || statusLabels.ready}</Caption>
          </Flex>}
          {speechPending && <Flex gap={token.marginXS} role="group" aria-label="Your message">
            <Button size="small" icon={chat.silencePaused ? <CaretRightOutlined /> : <PauseOutlined />} aria-keyshortcuts="P" onClick={chat.silencePaused ? chat.resumePendingSpeech : chat.pausePendingSpeech}>
              {chat.silencePaused ? 'Resume' : 'Pause'}{shortcutHint('P')}
            </Button>
            <Button size="small" type="primary" icon={<SendOutlined />} aria-keyshortcuts="S" onClick={chat.sendPendingSpeechNow}>Send{shortcutHint('S')}</Button>
            <Button size="small" type="text" aria-keyshortcuts="Escape" onClick={chat.cancelPendingSpeech}>Cancel{shortcutHint('Esc')}</Button>
          </Flex>}
        </Flex>
      </Flex>
    </Flex>
      </Card>
    </Flex>
    {renderPanels ? renderPanels(chat) : <LessonPanels activeSeconds={chat.activeSeconds} live={chat.recording} performance={chat.performance} cadence={chat.performanceCadence} messages={chat.messages} suggestions={chat.vocabulary}
      onRegenerateVocabulary={chat.regenerateVocabulary} vocabularyRegenerating={chat.vocabularyRegenerating} vocabularyNotice={chat.vocabularyNotice} />}
  </Flex>
}
