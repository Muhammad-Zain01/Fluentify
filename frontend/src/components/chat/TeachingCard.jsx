import {
  AimOutlined, BulbOutlined, CheckCircleFilled, CloseCircleFilled, EditOutlined, QuestionCircleOutlined, ReadOutlined, SoundOutlined,
  SwapOutlined,
} from '@ant-design/icons'
import { Avatar, Card, Col, Divider, Flex, Progress, Row, Tag, Tooltip, Typography, theme } from 'antd'
import { Fragment } from 'react'
import Caption from '../Caption'
import { semanticTone } from '../../theme/designSystem'
import { diffWords, MAX_CLUE_LEVEL } from '../../features/voice/replyParts'

// Visual teaching cards shown inside a tutor reply. Every value is model text,
// so it is rendered as plain text only. Descriptions are optional and shown only when sent.
const CARD_STYLES = {
  correction: { label: 'Correction', icon: EditOutlined, tone: 'warning' },
  alternative: { label: 'Another way to say it', icon: SwapOutlined, tone: 'neutral' },
  vocabulary: { label: 'Vocabulary', icon: ReadOutlined, tone: 'purple' },
  grammar: { label: 'Grammar pattern', icon: BulbOutlined, tone: 'primary' },
  pronunciation: { label: 'Pronunciation', icon: SoundOutlined, tone: 'purple' },
  practice: { label: 'Your turn', icon: AimOutlined, tone: 'success' },
  clue: { label: 'Fix it yourself', icon: QuestionCircleOutlined, tone: 'warning' },
}
const CLUE_PROMPTS = {
  1: 'There’s a mistake in this sentence. Can you fix it?',
  2: 'Look again. Here is a hint.',
  3: 'Which one is right?',
  4: 'Here’s the answer. Say it once, then make a new sentence with it.',
}

function useCardText() {
  const { token } = theme.useToken()
  return { fontSize: token.fontSizeLG, lineHeight: 1.5 }
}

function Highlighted({ segments, tone, deleted }) {
  const { token } = theme.useToken()
  const text = useCardText()
  const { color, background } = semanticTone(token, tone)
  return <Typography.Text style={text}>
    {segments.map((segment, index) => segment.changed
      ? <Typography.Text key={index} delete={deleted} strong={!deleted}
        style={{ ...text, color, background, borderRadius: token.borderRadiusXS, paddingInline: token.paddingXXS }}>
        {segment.text}
      </Typography.Text>
      : <span key={index}>{segment.text}</span>)}
  </Typography.Text>
}

/** Icon-led line: the icon carries the meaning (and its label for screen readers). */
function Line({ icon, children }) {
  const { token } = theme.useToken()
  return <Flex gap={token.marginXS} align="baseline" style={{ minWidth: 0 }}>
    <span style={{ flexShrink: 0 }}>{icon}</span>
    <span style={{ minWidth: 0 }}>{children}</span>
  </Flex>
}

/** Two sides of a change: side by side on wide screens, stacked on narrow ones. */
function Pair({ left, right }) {
  const { token } = theme.useToken()
  return <Row gutter={[token.margin, token.marginXXS]}>
    <Col xs={24} md={12}>{left}</Col>
    <Col xs={24} md={12}>{right}</Col>
  </Row>
}

function Correction({ data }) {
  const { token } = theme.useToken()
  return <Flex vertical gap={token.marginXS}>
    {data.items.map((item, index) => {
      const { before, after } = diffWords(item.original, item.corrected)
      return <Fragment key={index}>
        {index > 0 && <Divider style={{ margin: 0 }} />}
        <Flex vertical gap={token.marginXXS} role="group" aria-label={`Fix ${index + 1}`}>
          <Pair
            left={<Line icon={<CloseCircleFilled role="img" aria-label="You said" style={{ color: token.colorError }} />}>
              <Highlighted segments={before} tone="error" deleted />
            </Line>}
            right={<Line icon={<CheckCircleFilled role="img" aria-label="Better" style={{ color: token.colorSuccess }} />}>
              <Highlighted segments={after} tone="success" />
            </Line>} />
          {item.reason && <Caption>{item.reason}</Caption>}
        </Flex>
      </Fragment>
    })}
  </Flex>
}

function Alternative({ data }) {
  const { token } = theme.useToken()
  const text = useCardText()
  return <Flex vertical gap={token.marginXXS}>
    <Pair
      left={<Typography.Text type="secondary" style={text}>{data.original}</Typography.Text>}
      right={<Typography.Text strong style={text}>{data.alternative}</Typography.Text>} />
    {data.explanation && <Caption>{data.explanation}</Caption>}
  </Flex>
}

function Example({ children }) {
  return <Caption italic>“{children}”</Caption>
}

function Vocabulary({ data }) {
  const text = useCardText()
  return <>
    <Typography.Text style={text}><Typography.Text strong style={text}>{data.expression}</Typography.Text> — {data.meaning}</Typography.Text>
    {data.example && <Example>{data.example}</Example>}
  </>
}

function Grammar({ data }) {
  const { token } = theme.useToken()
  const text = useCardText()
  return <>
    <Flex gap={token.marginXS} align="baseline" wrap>
      <Typography.Text code style={text}>{data.pattern}</Typography.Text>
      <Typography.Text style={text}>{data.rule}</Typography.Text>
    </Flex>
    {data.example && <Example>{data.example}</Example>}
  </>
}

function Pronunciation({ data }) {
  const { token } = theme.useToken()
  const text = useCardText()
  return <>
    <Flex gap={token.marginSM} align="baseline" wrap>
      <Typography.Text strong style={text}>{data.word}</Typography.Text>
      <Tooltip title="Approximate: sounds vary by accent">
        <Typography.Text style={{ ...text, letterSpacing: '0.04em' }} aria-label={`Say it like ${data.pronunciation}`}>{data.pronunciation}</Typography.Text>
      </Tooltip>
    </Flex>
    {data.tip && <Caption>{data.tip}</Caption>}
  </>
}

function Practice({ data }) {
  const { token } = theme.useToken()
  const text = useCardText()
  return <>
    <Typography.Text strong style={text}>{data.instruction}</Typography.Text>
    {data.hint && <Caption><BulbOutlined style={{ marginInlineEnd: token.marginXXS }} />{data.hint}</Caption>}
  </>
}

/** The learner's own sentence and the hint for this level; the fix appears only at the last level. */
function Clue({ data }) {
  const { token } = theme.useToken()
  const text = useCardText()
  const answered = data.level === MAX_CLUE_LEVEL
  return <Flex vertical gap={token.marginXS}>
    <Flex align="center" gap={token.marginXS} wrap>
      <Progress steps={MAX_CLUE_LEVEL} percent={(data.level / MAX_CLUE_LEVEL) * 100} showInfo={false} size={[token.marginSM, 4]}
        strokeColor={answered ? token.colorSuccess : token.colorWarning} aria-label={`Hint ${data.level} of ${MAX_CLUE_LEVEL}`} />
      <Caption>{CLUE_PROMPTS[data.level]}</Caption>
    </Flex>
    <Line icon={<CloseCircleFilled role="img" aria-label="Your sentence" style={{ color: token.colorWarning }} />}>
      <Typography.Text italic style={text}>“{data.sentence}”</Typography.Text>
    </Line>
    {data.hint && <Caption><BulbOutlined style={{ marginInlineEnd: token.marginXXS }} />{data.hint}</Caption>}
    {data.choices && <Flex gap={token.marginXXS} wrap role="list" aria-label="Choices">
      {data.choices.map(choice => <Tag key={choice} role="listitem" style={{ fontSize: token.fontSize, paddingBlock: token.paddingXXS }}>{choice}</Tag>)}
    </Flex>}
    {answered && data.answer && <Line icon={<CheckCircleFilled role="img" aria-label="Answer" style={{ color: token.colorSuccess }} />}>
      <Typography.Text strong style={text}>{data.answer}</Typography.Text>
    </Line>}
  </Flex>
}

const BODIES = { clue: Clue, correction: Correction, alternative: Alternative, vocabulary: Vocabulary, grammar: Grammar, pronunciation: Pronunciation, practice: Practice }

export default function TeachingCard({ card }) {
  const { token } = theme.useToken()
  const style = CARD_STYLES[card.type]
  const Body = BODIES[card.type]
  if (!style || !Body) return null
  const { color, background } = semanticTone(token, style.tone)
  const Icon = style.icon
  const fixes = card.type === 'correction' ? card.data.items.length : 0
  const label = card.type === 'clue' && card.data.level === MAX_CLUE_LEVEL ? 'The answer' : fixes > 1 ? `${style.label}s · ${fixes}` : style.label
  return <Card size="small" className="teaching-card" role="group" aria-label={`${label} card`}
    styles={{ body: { padding: `${token.paddingXS}px ${token.paddingSM}px` } }}>
    <Flex vertical gap={token.marginXS}>
      <Flex align="center" gap={token.marginXS}>
        <Avatar size={token.fontSizeHeading3 + token.paddingXXS} icon={<Icon />} style={{ color, background, fontSize: token.fontSizeSM, flexShrink: 0 }} aria-hidden="true" />
        <Typography.Text strong style={{ color, fontSize: token.fontSizeSM }}>{label}</Typography.Text>
      </Flex>
      <Body data={card.data} />
    </Flex>
  </Card>
}
