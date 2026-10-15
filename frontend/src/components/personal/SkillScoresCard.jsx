import { ArrowDownOutlined, ArrowUpOutlined, ReadOutlined, SafetyCertificateOutlined, SoundOutlined } from '@ant-design/icons'
import { Avatar, Card, Flex, Progress, Typography, theme } from 'antd'
import { semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'
import PreviewTag from './PreviewTag'

const SKILLS = [
  { key: 'grammar', title: 'Grammar', icon: <SafetyCertificateOutlined />, tone: 'success' },
  { key: 'vocabulary', title: 'Vocabulary', icon: <ReadOutlined />, tone: 'purple' },
  { key: 'fluency', title: 'Fluency', icon: <SoundOutlined />, tone: 'primary' },
]

function Change({ value }) {
  const { token } = theme.useToken()
  if (!value) return <Caption>±0</Caption>
  const up = value > 0
  return <Typography.Text style={{ color: up ? token.colorSuccess : token.colorError, fontSize: token.fontSizeSM, whiteSpace: 'nowrap' }}>
    {up ? <ArrowUpOutlined /> : <ArrowDownOutlined />} {Math.abs(value)}
  </Typography.Text>
}

/** Latest score per skill with its change since the previous week. */
export default function SkillScoresCard({ scores, changes = {}, preview = false }) {
  const { token } = theme.useToken()
  return <Card className="metric-card" style={{ height: '100%' }}>
    <Flex vertical gap={token.margin}>
      <Flex justify="space-between" align="center" gap="small">
        <Caption>Skill scores · change this week</Caption>
        {preview && <PreviewTag />}
      </Flex>
      <Flex vertical gap={token.marginSM} role="list" aria-label="Skill scores">
        {SKILLS.map(skill => {
          const tone = semanticTone(token, skill.tone)
          const score = scores[skill.key]
          return <Flex key={skill.key} align="center" gap={token.marginSM} role="listitem"
            aria-label={`${skill.title}: ${score ?? 'not scored'} out of 100`}>
            <Avatar size={token.controlHeight} icon={skill.icon} style={{ ...tone, flexShrink: 0 }} aria-hidden="true" />
            <Typography.Text style={{ width: 84, flexShrink: 0 }}>{skill.title}</Typography.Text>
            <Progress percent={score ?? 0} showInfo={false} size={{ height: 8 }} strokeColor={tone.color} railColor={token.colorFillSecondary}
              style={{ flex: 1, minWidth: 0, margin: 0 }} aria-hidden="true" />
            <Typography.Text strong style={{ width: 32, textAlign: 'end', fontVariantNumeric: 'tabular-nums' }}>{score ?? '—'}</Typography.Text>
            <span style={{ width: 36, flexShrink: 0 }}><Change value={changes[skill.key]} /></span>
          </Flex>
        })}
      </Flex>
    </Flex>
  </Card>
}
