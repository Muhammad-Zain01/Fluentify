import { useEffect, useRef, useState } from 'react'
import { App as AntApp, Alert, Avatar, Button, Card, ConfigProvider, Input, Switch, Tag, Tooltip } from 'antd'
import useVoiceChat from './useVoiceChat'

function Icon({ name, size = 20, ...props }) {
  const paths = {
    chat: <><path d="M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l-2 2V11.5a9.5 9.5 0 0 1 19 0Z" /><path d="M7 10h8M7 14h5" /></>,
    mic: <><rect x="9" y="2" width="6" height="13" rx="3" /><path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3M8 22h8" /></>,
    arrow: <><path d="m12 5 7 7-7 7M5 12h14" /></>,
    send: <><path d="m22 2-7 20-4-9-9-4 20-7ZM11 13 22 2" /></>,
    plus: <path d="M12 5v14M5 12h14" />,
    sound: <><path d="m11 5-6 4H2v6h3l6 4V5ZM15 8a6 6 0 0 1 0 8M18 5a10 10 0 0 1 0 14" /></>,
    sparkle: <><path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5L12 3ZM20 2v4M18 4h4" /></>,
    leaf: <><path d="M20 3c-11-1-17 4-15 11s15 6 15-11ZM5 20 16 8" /></>,
    coffee: <><path d="M3 8h14v7a5 5 0 0 1-5 5H8a5 5 0 0 1-5-5V8ZM17 9h2a3 3 0 0 1 0 6h-2M6 3v2M10 2v3M14 3v2" /></>,
    globe: <><circle cx="12" cy="12" r="9" /><ellipse cx="12" cy="12" rx="4" ry="9" /><path d="M3 12h18" /></>,
    briefcase: <><rect x="3" y="7" width="18" height="14" rx="2" /><path d="M8 7V3h8v4M3 12a23 23 0 0 0 18 0M12 11v4" /></>,
    check: <path d="m5 12 4 4L19 6" />,
    refresh: <><path d="M20 7v5h-5M4 17v-5h5" /><path d="M6 6a8 8 0 0 1 14 6M18 18a8 8 0 0 1-14-6" /></>,
    play: <path d="m8 5 11 7-11 7V5Z" />,
    stop: <rect x="6" y="6" width="12" height="12" rx="2" />,
    help: <><circle cx="12" cy="12" r="9" /><path d="M9.5 9a2.5 2.5 0 1 1 4 2c-1 .5-1.5 1-1.5 2M12 17h.01" /></>,
  }
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...props}>{paths[name]}</svg>
}

function Waveform({ active = false, large = false }) {
  return <span className={`waveform ${active ? 'is-active' : ''} ${large ? 'large' : ''}`} aria-hidden="true">
    {[14, 25, 36, 20, 46, 30, 54, 36, 22, 40, 26, 16].map((height, index) => <i key={index} style={{ '--bar-height': `${height}px`, '--delay': `${index * 0.08}s` }} />)}
  </span>
}

const topics = [
  { icon: 'coffee', title: 'Everyday life', description: 'Small talk, big confidence', prompt: 'Let’s practice a casual conversation about my day.' },
  { icon: 'globe', title: 'Travel & explore', description: 'Your next adventure awaits', prompt: 'Let’s practice English for traveling. Pretend we are at a café abroad.' },
  { icon: 'briefcase', title: 'Work & career', description: 'Find your professional voice', prompt: 'Help me practice introducing myself in a job interview.' },
]
const statusLabels = { ready: 'Ready when you are', listening: 'Listening to you…', transcribing: 'Turning your voice into words…', thinking: 'Mira is thinking…', speaking: 'Mira is replying…' }

function Practice() {
  const { message } = AntApp.useApp()
  const chat = useVoiceChat(message)
  const [draft, setDraft] = useState('')
  const bottomRef = useRef(null)
  const inputRef = useRef(null)
  const unavailable = chat.busy || chat.recording || chat.connection === 'connecting'
  const turns = chat.messages.filter(item => item.role === 'user').length

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }) }, [chat.messages, chat.status])

  async function send(value = draft) {
    if (await chat.sendText(value)) setDraft('')
  }

  function newConversation() {
    chat.reset()
    setDraft('')
    message.success('A fresh start. Let’s keep practicing!')
  }

  return <div className="app-shell">
    <aside className="sidebar">
      <a className="brand" href="/" aria-label="Fluent home"><span className="brand-icon"><Waveform /></span>fluent<span className="brand-dot">.</span></a>
      <div className="sidebar-section-label">YOUR LEARNING SPACE</div>
      <div className="active-nav"><Icon name="chat" /><span>Conversation</span><span className="nav-dot" /></div>
      <Button className="new-chat" icon={<Icon name="plus" size={17} />} onClick={newConversation}>New conversation</Button>
      <div className="sidebar-note"><span className="tiny-label">A LITTLE, EVERY DAY</span><h3>Find your voice.</h3><p>Every conversation is a step toward more confident English.</p><div className="note-illustration"><Icon name="leaf" size={40} /><span>One sentence at a time.</span></div></div>
      <div className="sidebar-bottom"><Avatar size={36} className="user-avatar">Y</Avatar><div><strong>Your practice space</strong><span>Make yourself at home</span></div></div>
    </aside>

    <main className="main-content">
      <header className="page-header"><div className="breadcrumb">Your learning space <span>/</span> <strong>Conversation</strong></div><Tag className="preview-tag">EARLY PREVIEW</Tag></header>
      <div className="page-title"><div><div className="eyebrow">LET’S TALK ENGLISH</div><h1>A little practice. A lot of progress.</h1><p>A friendly space to speak, make mistakes, and get better.</p></div><span className="title-decoration"><Icon name="sparkle" size={26} /></span></div>

      <div className="workspace">
        <Card className="conversation-card">
          <div className="conversation-header"><div className="tutor-identity"><Avatar size={44} className="tutor-avatar"><Icon name="sparkle" size={22} /></Avatar><div><h2>Mira <Tag>AI TUTOR</Tag></h2><span className="tutor-status"><i className={chat.connection === 'connected' ? 'connected' : ''} />{chat.connection === 'connecting' ? 'Connecting…' : chat.connection === 'connected' ? 'Here to help you practice' : 'Your English conversation partner'}</span></div></div><Tooltip title="Automatically play spoken replies"><div className="audio-toggle"><Icon name="sound" size={17} /><span>Voice replies</span><Switch size="small" checked={!chat.muted} onChange={value => chat.toggleMuted(!value)} aria-label="Voice replies" /></div></Tooltip></div>

          <div className="chat-scroll" role="log" aria-label="Conversation with Mira" aria-live="polite">
            <div className="conversation-date">YOUR CONVERSATION STARTS HERE</div>
            <div className="chat-message assistant"><Avatar size={30} className="tutor-avatar"><Icon name="sparkle" size={16} /></Avatar><div className="message-content"><span className="message-author">Mira</span><div className="message-bubble">Hi, I’m Mira, your English practice partner. Tell me about your day, or pick a topic below. We’ll take it one conversation at a time.<span className="welcome-wave"> 👋</span></div></div></div>
            {!chat.messages.length && <div className="empty-conversation"><div className="voice-orb"><Waveform large /></div><h2>Your voice belongs here.</h2><p>No perfect sentences needed.<br />Just a little curiosity and a willingness to try.</p><div className="starter-topics">{topics.map(topic => <Button key={topic.title} onClick={() => send(topic.prompt)} disabled={unavailable} icon={<Icon name={topic.icon} size={16} />}>{topic.title}<Icon name="arrow" size={14} /></Button>)}</div></div>}
            {chat.messages.map(item => <div className={`chat-message ${item.role}`} key={item.id}><Avatar size={30} className={item.role === 'assistant' ? 'tutor-avatar' : 'user-avatar'}>{item.role === 'assistant' ? <Icon name="sparkle" size={16} /> : 'Y'}</Avatar><div className="message-content"><span className="message-author">{item.role === 'assistant' ? 'Mira' : 'You'}{item.voice && <span className="voice-label"><Icon name="mic" size={11} /> Voice message</span>}</span><div className="message-bubble">{item.text}</div>{item.audio?.length > 0 && <Button type="text" size="small" className="play-reply" icon={<Icon name={chat.playingId === item.id ? 'stop' : 'play'} size={13} />} disabled={unavailable} onClick={() => chat.replay(item)}>{chat.playingId === item.id ? 'Stop audio' : 'Play reply'}</Button>}</div></div>)}
            {chat.busy && <div className="chat-message assistant"><Avatar size={30} className="tutor-avatar"><Icon name="sparkle" size={16} /></Avatar><div className="thinking-indicator" role="status"><span className="typing-dots"><i /><i /><i /></span>{statusLabels[chat.status]}</div></div>}
            <div ref={bottomRef} />
          </div>

          <div className="composer">
            {chat.error && <Alert type="error" showIcon title={chat.error} className="connection-error" />}
            <div className={`voice-composer ${chat.recording ? 'recording' : ''}`}><div className="voice-composer-copy"><span className="voice-caption">{chat.recording ? 'YOU HAVE THE FLOOR' : chat.busy ? 'ONE MOMENT' : 'LET’S HEAR YOU'}</span><strong>{chat.recording ? 'Speak freely. Click to send.' : chat.connection === 'connecting' ? 'Connecting to your tutor…' : statusLabels[chat.status] === statusLabels.ready ? 'Click the mic and say hello' : statusLabels[chat.status]}</strong><span>{chat.recording ? `${String(Math.floor(chat.seconds / 60)).padStart(2, '0')}:${String(chat.seconds % 60).padStart(2, '0')} · Up to 60 seconds` : 'Your tutor listens, then replies out loud.'}</span></div><Waveform active={chat.recording || !!chat.playingId} /><Tooltip title={chat.recording ? 'Stop recording and send' : 'Start recording'}><Button type="primary" shape="circle" className="record-button" icon={<Icon name={chat.recording ? 'stop' : 'mic'} size={24} />} loading={chat.connection === 'connecting' || chat.busy} disabled={chat.busy || chat.connection === 'connecting'} onClick={chat.recording ? chat.stopRecording : chat.startRecording} aria-label={chat.recording ? 'Stop recording and send' : 'Start recording'} /></Tooltip></div>
            <div className="text-composer"><Input.TextArea ref={inputRef} value={draft} onChange={event => setDraft(event.target.value)} placeholder="Prefer to type? Write a message…" autoSize={{ minRows: 1, maxRows: 4 }} maxLength={2000} disabled={unavailable} variant="borderless" aria-label="Your message" onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); send() } }} /><Tooltip title="Send message"><Button type="text" className="send-button" icon={<Icon name="send" size={19} />} disabled={unavailable || !draft.trim()} onClick={() => send()} aria-label="Send message" /></Tooltip></div>
            <div className="composer-hint"><span><Icon name="help" size={12} /> A safe space to make mistakes.</span><span>Enter to send · Shift + Enter for a new line</span></div>
          </div>
        </Card>

        <aside className="practice-panel"><div className="session-heading"><span className="tiny-label">TODAY’S PRACTICE</span><Icon name="leaf" size={19} /></div><h2>Good conversations<br />start with you.</h2><p className="panel-description">You don’t need a script. Just bring yourself.</p><div className="session-summary"><span className="session-count">{String(turns).padStart(2, '0')}</span><div><strong>{turns === 1 ? 'message sent' : 'messages sent'}</strong><span>{turns ? 'Keep the conversation going' : 'A fresh start, full of possibility'}</span></div></div><div className="panel-divider" /><span className="tiny-label">MAKE IT YOUR OWN</span><div className="practice-steps"><div><span className="step-icon"><Icon name="mic" size={16} /></span><p><strong>Speak naturally</strong><span>Click the mic. Say what’s on your mind. Click again to send.</span></p></div><div><span className="step-icon"><Icon name="sound" size={16} /></span><p><strong>Listen & learn</strong><span>Hear Mira’s reply and follow along in the conversation.</span></p></div><div><span className="step-icon"><Icon name="chat" size={16} /></span><p><strong>Keep it going</strong><span>Ask a question. Try a new word. There’s no rush.</span></p></div></div><div className="gentle-reminder"><Icon name="sparkle" size={20} /><span>Progress sounds like trying,<br />not like being perfect.</span></div><Button type="text" className="reset-button" icon={<Icon name="refresh" size={15} />} onClick={newConversation}>Start a fresh conversation</Button></aside>
      </div>
      <footer className="page-footer"><span>Made for real conversations, one day at a time.</span><span><i /> English practice, at your pace</span></footer>
    </main>
  </div>
}

export default function App() {
  return <ConfigProvider theme={{ token: { colorPrimary: '#7560d7', colorText: '#292b38', colorTextSecondary: '#858594', borderRadius: 12, fontFamily: '"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif', controlHeight: 40 }, components: { Button: { primaryShadow: 'none', defaultShadow: 'none' }, Card: { paddingLG: 0 } } }}><AntApp><Practice /></AntApp></ConfigProvider>
}
