import {
  AimOutlined, BulbOutlined, CheckCircleFilled, CloseCircleFilled, EditOutlined, ReadOutlined, SoundOutlined,
  SwapOutlined,
} from '@ant-design/icons'
import { Avatar, Card, Flex, Typography, theme } from 'antd'
import Caption from '../Caption'
import { chatText, semanticTone } from '../../theme/designSystem'
import { diffWords } from '../../features/voice/replyParts'

// Visual teaching cards shown inside a tutor reply. Every value is model text,
// so it is rendered as plain text only.
const CARD_STYLES = {
  correction: { label: 'Correction', icon: EditOutlined, tone: 'warning' },
  alternative: { label: 'Optional alternative', icon: SwapOutlined, tone: 'neutral' },
  vocabulary: { label: 'Vocabulary', icon: ReadOutlined, tone: 'purple' },
  grammar: { label: 'Grammar pattern', icon: BulbOutlined, tone: 'primary' },
  pronunciation: { label: 'Pronunciation', icon: SoundOutlined, tone: 'purple' },
  practice: { label: 'Your turn', icon: AimOutlined, tone: 'success' },
}

function Label({ children }) {
  const { token } = theme.useToken()
  return <Caption strong style={{ color: token.colorTextSecondary }}>{children}</Caption>
}

function Highlighted({ segments, tone, deleted }) {
  const { token } = theme.useToken()
  const { color, background } = semanticTone(token, tone)
  return <Typography.Text style={chatText}>
    {segments.map((segment, index) => segment.changed
      ? <Typography.Text key={index} delete={deleted} strong={!deleted}
        style={{ ...chatText, color, background, borderRadius: token.borderRadiusXS, paddingInline: token.paddingXXS }}>
        {segment.text}
      </Typography.Text>
      : <span key={index}>{segment.text}</span>)}
  </Typography.Text>
}

function Row({ icon, label, children }) {
  const { token } = theme.useToken()
  return <Flex gap={token.marginXS} align="flex-start">
    <span style={{ lineHeight: `${chatText.fontSize * chatText.lineHeight}px` }}>{icon}</span>
    <Flex vertical gap={0} style={{ minWidth: 0 }}>
      <Label>{label}</Label>
      {children}
    </Flex>
  </Flex>
}

function Correction({ data }) {
  const { token } = theme.useToken()
  const { before, after } = diffWords(data.original, data.corrected)
  return <>
    <Row icon={<CloseCircleFilled style={{ color: token.colorError }} />} label="You said">
      <Highlighted segments={before} tone="error" deleted />
    </Row>
    <Row icon={<CheckCircleFilled style={{ color: token.colorSuccess }} />} label="Correct">
      <Highlighted segments={after} tone="success" />
    </Row>
    <Caption>{data.reason}</Caption>
  </>
}

function Alternative({ data }) {
  return <>
    <Flex vertical gap={0}>
      <Label>Your version</Label>
      <Typography.Text style={chatText}>{data.original}</Typography.Text>
    </Flex>
    <Flex vertical gap={0}>
      <Label>Another way to say it</Label>
      <Typography.Text strong style={chatText}>{data.alternative}</Typography.Text>
    </Flex>
    <Caption>{data.explanation}</Caption>
  </>
}

function Example({ children }) {
  return <Typography.Text italic type="secondary">“{children}”</Typography.Text>
}

function Vocabulary({ data }) {
  const { token } = theme.useToken()
  return <>
    <Typography.Text strong style={{ fontSize: token.fontSizeLG }}>{data.expression}</Typography.Text>
    <Typography.Text>{data.meaning}</Typography.Text>
    <Example>{data.example}</Example>
  </>
}

function Grammar({ data }) {
  return <>
    <Typography.Text>{data.rule}</Typography.Text>
    <Typography.Text code>{data.pattern}</Typography.Text>
    <Example>{data.example}</Example>
  </>
}

function Pronunciation({ data }) {
  const { token } = theme.useToken()
  return <>
    <Flex gap={token.marginSM} align="baseline" wrap>
      <Typography.Text strong style={{ fontSize: token.fontSizeLG }}>{data.word}</Typography.Text>
      <Typography.Text style={{ fontSize: token.fontSizeLG, letterSpacing: '0.04em' }}
        aria-label={`Say it like ${data.pronunciation}`}>{data.pronunciation}</Typography.Text>
    </Flex>
    <Typography.Text>{data.tip}</Typography.Text>
    <Caption>Written cues are approximate and vary by accent.</Caption>
  </>
}

function Practice({ data }) {
  const { token } = theme.useToken()
  return <>
    <Typography.Text strong style={chatText}>{data.instruction}</Typography.Text>
    {data.hint && <Caption><BulbOutlined style={{ marginInlineEnd: token.marginXXS }} />{data.hint}</Caption>}
    <Caption>Answer by speaking or typing below.</Caption>
  </>
}

const BODIES = { correction: Correction, alternative: Alternative, vocabulary: Vocabulary, grammar: Grammar, pronunciation: Pronunciation, practice: Practice }

export default function TeachingCard({ card }) {
  const { token } = theme.useToken()
  const style = CARD_STYLES[card.type]
  const Body = BODIES[card.type]
  if (!style || !Body) return null
  const { color, background } = semanticTone(token, style.tone)
  const Icon = style.icon
  return <Card size="small" className="teaching-card" role="group" aria-label={`${style.label} card`}
    styles={{ body: { padding: `${token.paddingSM}px ${token.padding}px` } }}>
    <Flex vertical gap={token.marginXS}>
      <Flex align="center" gap={token.marginXS}>
        <Avatar size={token.controlHeightSM} icon={<Icon />} style={{ color, background, fontSize: token.fontSize, flexShrink: 0 }} />
        <Typography.Text strong style={{ color }}>{style.label}</Typography.Text>
      </Flex>
      <Body data={card.data} />
    </Flex>
  </Card>
}
