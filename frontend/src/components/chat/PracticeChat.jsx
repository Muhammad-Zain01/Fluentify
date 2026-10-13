import { useEffect, useRef, useState } from 'react'
import { ArrowLeftOutlined, AudioMutedOutlined, AudioOutlined, LeftOutlined, RightOutlined, RobotOutlined, TableOutlined, PlusOutlined, SendOutlined, StopOutlined } from '@ant-design/icons'
import { Alert, Avatar, Button, Card, Dropdown, Flex, Grid, Input, Modal, Progress, Spin, Tag, Tooltip, Typography, App as AntApp, theme } from 'antd'
import useVoiceChat from '../../features/voice/useVoiceChat'
import { useCreateSession } from '../../features/sessions/useCreateSession'
import ChatMessage from './ChatMessage'
import LessonPanels from './LessonPanels'
import { ReferenceAvatar, ReferenceWaveform } from './ReferenceAssets'
import { lessonPreview, phraseMatches } from '../../features/sessions/lessonPreview'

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
  const { token } = theme.useToken()
  const mobile = Grid.useBreakpoint().sm === false
  const chat = useVoiceChat(message, sessionId)
  const { creating: creatingSession, error: sessionError, startNewSession } = useCreateSession()
  const [draft, setDraft] = useState('')
  const [showText, setShowText] = useState(false)
  const [showExample, setShowExample] = useState(true)
  const bottomRef = useRef(null)
  const unavailable = chat.busy || chat.recording || chat.voiceStarting || chat.connection === 'connecting'
  const voiceActive = chat.recording || chat.voiceStarting
  const preview = showExample && !chat.messages.length && chat.connection === 'disconnected' && !voiceActive
  const matches = phraseMatches(chat.messages)

  useEffect(() => {
    if (!preview) bottomRef.current?.scrollIntoView({ block: 'nearest' })
  }, [chat.messages, chat.status, preview])

  async function send() {
    setShowExample(false)
    if (await chat.sendText(draft)) setDraft('')
  }

  function toggleVoice() {
    setShowExample(false)
    if (voiceActive) chat.stopConversation()
    else void chat.startConversation()
  }

  function newConversation() {
    void startNewSession(chat.reset)
  }

  return <div className="lesson-workspace">
    <Flex vertical gap="small" className="lesson-conversation-column">
      <Card className="lesson-header" styles={{ body: { padding: token.padding } }}>
        <Flex align="flex-start" gap="large">
          <ReferenceAvatar size={mobile ? 48 : 76} lesson />
          <Flex vertical gap="small" className="lesson-heading-text">
            <Flex gap="small" align="center" wrap><Typography.Title level={3} className="page-title" style={{ fontSize: mobile ? token.fontSizeHeading3 : token.fontSizeHeading2 }}>Lesson: {lessonPreview.title}</Typography.Title><Tooltip title="Reference lesson, example transcript and scores. Sample messages are never saved or sent to the tutor."><Tag>{preview ? 'Preview' : 'Practice'}</Tag></Tooltip></Flex>
            <Typography.Text type="secondary" style={{ fontSize: token.fontSizeLG }}>{lessonPreview.description}</Typography.Text>
            <Flex gap="small" wrap>{lessonPreview.phrases.map(phrase => <Tag key={phrase.text} style={{ padding: '4px 12px', color: token.colorPrimary, background: token.colorPrimaryBg, border: 0, borderRadius: token.borderRadiusLG }}>{phrase.text}</Tag>)}</Flex>
          </Flex>
          {!mobile && <Tooltip title="Lesson navigation is not connected yet"><Button className="lesson-navigation" onClick={() => Modal.info({ title: 'Reference lesson', content: 'The design shows lesson 3 of 10. A lesson library and lesson navigation are not connected yet.' })}><LeftOutlined /> Lesson 3 of 10 <RightOutlined /></Button></Tooltip>}
        </Flex>
      </Card>
      <Card className="lesson-chat-card" styles={{ body: { padding: token.paddingSM, height: '100%', display: 'flex', flexDirection: 'column' } }}>
    <Flex vertical className="chat-session">
      <Flex vertical gap={preview ? token.marginXS : token.margin} className="chat-history" style={preview ? { paddingBottom: 0 } : undefined} role="log" aria-label="Conversation with Mira" aria-live="polite">
        {preview ? lessonPreview.messages.map((item, index) => <ChatMessage key={`preview-${index}`} item={item} chat={chat} preview />) : <>
          <ChatMessage item={{ role: 'assistant', text: 'Hi, I’m Mira. Tell me about your day, and let’s practice English together.' }} chat={chat} />
          {chat.messages.map(item => <ChatMessage key={item.id} item={item} chat={chat} />)}
        </>}
        {preview && <Flex gap="middle" align="center"><Avatar size={32} icon={<RobotOutlined />} style={{ background: token.colorPrimaryBg, color: token.colorPrimary }} /><Tooltip title="Example typing indicator"><Tag style={{ background: token.colorFillAlter, border: 0 }}>•••</Tag></Tooltip></Flex>}
        <div ref={bottomRef} />
      </Flex>

      <Flex vertical gap={token.marginXXS} className="chat-composer" style={{ paddingTop: 0 }}>
        {(sessionError || chat.error) && <Alert type="error" showIcon title={sessionError || chat.error} />}
        {chat.silenceCountdown > 0 && <Flex vertical gap="small" className="speech-confirmation" style={{ padding: token.paddingXS, border: `${token.lineWidth}px solid ${token.colorBorder}`, borderRadius: token.borderRadiusSM }} role="status" aria-live="polite">
          <Flex justify="space-between" align="center" gap="middle">
            <Typography.Text>I heard you. Sending in {Math.ceil(chat.silenceCountdown / 1000)}s.</Typography.Text>
            <Button size="small" onClick={chat.cancelPendingSpeech}>Cancel send</Button>
          </Flex>
          <Progress percent={chat.silenceProgress} showInfo={false} />
          <Typography.Text type="secondary">Speak again to continue this turn.</Typography.Text>
        </Flex>}
        {showText && <Input.TextArea
          size={mobile ? 'large' : 'middle'}
          value={draft}
          onChange={event => setDraft(event.target.value)}
          placeholder="Write a message…"
          autoSize={{ minRows: 1, maxRows: 4 }}
          style={{ fontSize: mobile ? token.fontSizeLG : token.fontSize, minHeight: mobile ? token.controlHeightLG : token.controlHeight }}
          maxLength={2000}
          disabled={unavailable}
          aria-label="Your message"
          onKeyDown={event => {
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault()
              send()
            }
          }}
        />}
        <Flex align="center" justify="space-between" gap="middle" className="lesson-voice-composer" style={{ padding: `${token.paddingXXS}px ${token.paddingSM}px`, border: `${token.lineWidth}px solid ${token.colorBorderSecondary}`, borderRadius: 48 }}>
          <Dropdown trigger={['click']} menu={{ items: [
            { key: 'text', icon: <TableOutlined />, label: showText ? 'Hide text input' : 'Type a message' },
            { key: 'new', icon: <PlusOutlined />, label: 'New conversation', disabled: creatingSession },
            { key: 'back', icon: <ArrowLeftOutlined />, label: 'Back to dashboard' },
          ], onClick: ({ key }) => { if (key === 'text') setShowText(value => !value); else if (key === 'new') newConversation(); else onBack() } }}>
            <Button type="text" shape="circle" size="large" icon={<TableOutlined />} aria-label="Text input and chat actions" loading={creatingSession} style={{ background: token.colorFillAlter, width: 60, height: 60, fontSize: 24 }} />
          </Dropdown>
          <Flex gap="middle" align="center" justify="center" className="voice-waveform-controls">
            {!mobile && <ReferenceWaveform />}
            <Button shape="circle" type="primary" className="lesson-microphone" icon={voiceActive ? <StopOutlined /> : <AudioOutlined />} aria-label={voiceActive ? 'End conversation' : 'Start conversation'} danger={voiceActive} loading={chat.voiceStarting} disabled={!voiceActive && (chat.busy || chat.connection === 'connecting')} onClick={toggleVoice} style={{ width: 76, height: 76, fontSize: 32, boxShadow: `0 0 0 4px ${token.colorPrimaryBg}` }} />
            {!mobile && <ReferenceWaveform right />}
          </Flex>
          <Button type="text" shape="circle" size="large" icon={<SendOutlined />} aria-label="Send" disabled={unavailable || !draft.trim()} onClick={send} style={{ color: token.colorPrimary, background: token.colorPrimaryBg, width: 60, height: 60, fontSize: 24 }} />
        </Flex>
        <Flex justify="center" align="center" gap="small" wrap>
          <Flex align="center" gap="small" role="status" aria-live="polite">
            {(chat.busy || chat.voiceStarting || chat.connection === 'connecting') && <Spin size="small" />}
            <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{preview ? 'Click to speak' : chat.connection === 'connecting' ? 'Connecting…' : chat.voiceStarting ? 'Preparing microphone…' : statusLabels[chat.status] || statusLabels.ready}</Typography.Text>
          </Flex>
          {chat.recording && <Button
              size="small"
              icon={chat.muted ? <AudioOutlined /> : <AudioMutedOutlined />}
              onClick={chat.toggleMute}
              aria-label={chat.muted ? 'Unmute microphone' : 'Mute microphone'}
            >{chat.muted ? 'Unmute' : 'Mute'}</Button>}
        </Flex>
      </Flex>
    </Flex>
      </Card>
    </Flex>
    <LessonPanels preview={preview} matches={matches} />
  </div>
}
