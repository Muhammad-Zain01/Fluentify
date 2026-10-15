import {
  ApartmentOutlined, CommentOutlined, ReadOutlined, SafetyCertificateOutlined, SoundOutlined, StarOutlined,
} from '@ant-design/icons'
import { Avatar, Card, Flex, Progress, Tag, Tooltip, Typography, theme } from 'antd'
import { changeLabel, levelRemaining } from '../../features/progress/presentation'
import { semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'

// Known skills get their own icon and colour; a new skill still renders with the fallback.
const SKILL_STYLE = {
  grammar: { icon: <SafetyCertificateOutlined />, tone: 'success' },
  vocabulary: { icon: <ReadOutlined />, tone: 'purple' },
  naturalness: { icon: <CommentOutlined />, tone: 'warning' },
  coherence: { icon: <ApartmentOutlined />, tone: 'neutral' },
  fluency: { icon: <SoundOutlined />, tone: 'primary' },
}
const FALLBACK = { icon: <StarOutlined />, tone: 'primary' }

/** The note, then the 0–100 score and its change, for the hover text. */
function details(skill) {
  const change = changeLabel(skill.change)
  const score = skill.score == null ? null : `Score ${skill.score}/100${change ? ` (${change} since the last report)` : ''}`
  return [skill.note, score].filter(Boolean)
}

function SkillRow({ skill }) {
  const { token } = theme.useToken()
  const style = SKILL_STYLE[skill.key] || FALLBACK
  const tone = semanticTone(token, style.tone)
  const level = skill.level
  const summary = level ? `${level.code}, ${level.progress}% through, ${levelRemaining(level)}` : 'not enough evidence'
  const lines = details(skill)
  const row = <Flex align="center" gap={token.marginSM} role="listitem" tabIndex={lines.length ? 0 : undefined}
    aria-label={`${skill.label}: ${summary}${lines.length ? `. ${lines.join('. ')}` : ''}`}>
    <Avatar size={token.controlHeight} icon={style.icon} style={{ ...tone, flexShrink: 0 }} aria-hidden="true" />
    <Typography.Text style={{ width: 96, flexShrink: 0 }}>{skill.label}</Typography.Text>
    <Tag bordered={false} style={{ ...tone, width: 36, textAlign: 'center', marginInlineEnd: 0, flexShrink: 0 }} aria-hidden="true">
      {level?.code ?? '—'}
    </Tag>
    <Progress percent={level?.progress ?? 0} showInfo={false} size={{ height: 8 }} strokeColor={tone.color} railColor={token.colorFillSecondary}
      style={{ flex: 1, minWidth: 0, margin: 0 }} aria-hidden="true" />
    <Caption style={{ width: 84, flexShrink: 0, textAlign: 'end', whiteSpace: 'nowrap', fontVariantNumeric: 'tabular-nums' }} aria-hidden="true">
      {level ? levelRemaining(level) : 'No evidence'}
    </Caption>
  </Flex>
  if (!lines.length) return row
  return <Tooltip title={<Flex vertical gap={token.marginXXS}>{lines.map(line => <span key={line}>{line}</span>)}</Flex>} placement="left">{row}</Tooltip>
}

/** Each skill's own CEFR level and how much of it is left before the next level. */
export default function SkillScoresCard({ skills, placeholder }) {
  const { token } = theme.useToken()
  return <Card className="metric-card" style={{ height: '100%' }}>
    <Flex vertical gap={token.margin} style={{ height: '100%' }}>
      <Caption>Skill levels · progress to the next level</Caption>
      {!skills?.length ? placeholder : <Flex vertical gap={token.marginSM} role="list" aria-label="Skill levels">
        {skills.map(skill => <SkillRow key={skill.key} skill={skill} />)}
      </Flex>}
    </Flex>
  </Card>
}
