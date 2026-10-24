import { Avatar, Card, Empty, Flex, Progress, Tooltip, Typography, theme } from 'antd'
import { useEffect, useState } from 'react'
import { CEFR_SCALE, changeLabel, levelRemaining, progressBand } from '../../features/progress/presentation'
import { semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'

const RING_SIZE = 56

/** Solid colours per progress band: red when a level has just started, green when nearly done. */
function progressColors(token, percent) {
  const colors = {
    low: { stroke: token.colorError, text: token.colorErrorText },
    building: { stroke: token.orange, text: token.orange7 },
    good: { stroke: token.colorWarning, text: token.colorWarningText },
    near: { stroke: token.colorSuccess, text: token.colorSuccessText },
  }
  return colors[progressBand(percent)]
}

/** False on the first frame, then true: bars and rings fill from zero once. Skipped for reduced motion. */
function useFilled() {
  const [filled, setFilled] = useState(() => typeof window !== 'undefined'
    && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)
  useEffect(() => {
    if (filled) return undefined
    const frame = requestAnimationFrame(() => setFilled(true))
    return () => cancelAnimationFrame(frame)
  }, [filled])
  return filled
}

/** One thin bar per CEFR level: passed levels full, the current one partly, the rest empty. */
function LevelScale({ level, filled }) {
  const { token } = theme.useToken()
  const current = CEFR_SCALE.findIndex(step => step.code === level.code)
  return <Flex gap={token.marginXXS} role="list" aria-label={`CEFR scale: ${level.progress}% through ${level.code}`}>
    {CEFR_SCALE.map((step, index) => {
      const percent = index < current ? 100 : index === current ? level.progress : 0
      return <Flex vertical key={step.code} gap={2} role="listitem" style={{ flex: 1, minWidth: 0 }}
        aria-label={`${step.code}${index < current ? ', passed' : index === current ? ', current' : ''}`}>
        <Progress percent={filled ? percent : 0} showInfo={false} size={{ height: 6 }} railColor={token.colorFillSecondary}
          strokeColor={progressColors(token, percent).stroke} style={{ margin: 0 }} aria-hidden="true" />
        <Typography.Text type={index === current ? undefined : 'secondary'} strong={index === current}
          style={{ fontSize: token.fontSizeSM, lineHeight: 1.4, textAlign: 'center' }}>{step.code}</Typography.Text>
      </Flex>
    })}
  </Flex>
}

/** One skill as a ring: its level in the middle, progress through that level around it. */
function SkillRing({ skill, filled }) {
  const { token } = theme.useToken()
  const level = skill.level
  const colors = progressColors(token, level?.progress ?? 0)
  const change = changeLabel(skill.change)
  const lines = [
    skill.note,
    level && `${level.progress}% through ${level.code} · ${levelRemaining(level)}`,
    skill.score != null && `Score ${skill.score}/100${change ? ` (${change} since the last report)` : ''}`,
  ].filter(Boolean)
  return <Tooltip title={<Flex vertical gap={token.marginXXS}>{lines.map(line => <span key={line}>{line}</span>)}</Flex>}>
    <Flex vertical align="center" gap={token.marginXXS} role="listitem" tabIndex={0} className="skill-ring"
      aria-label={`${skill.label}: ${level ? `${level.code}, ${levelRemaining(level)}` : 'not enough evidence'}`}>
      <Progress type="circle" size={RING_SIZE} strokeWidth={9} percent={filled ? level?.progress ?? 0 : 0}
        strokeColor={colors.stroke} railColor={token.colorFillSecondary}
        format={() => <span style={{ fontSize: token.fontSize, fontWeight: token.fontWeightStrong, color: level ? colors.text : token.colorTextSecondary }}>
          {level?.code ?? '—'}
        </span>} />
      <Typography.Text style={{ fontSize: token.fontSizeSM, lineHeight: 1.3 }}>{skill.label}</Typography.Text>
      <Caption style={{ lineHeight: 1.3, whiteSpace: 'nowrap' }}>{level ? levelRemaining(level) : 'No evidence'}</Caption>
    </Flex>
  </Tooltip>
}

/** The overall level (the mean of the skills) and each skill, in one compact card. */
export default function LevelOverviewCard({ report, placeholder }) {
  const { token } = theme.useToken()
  const filled = useFilled()
  const level = report?.level
  if (!level) {
    return <Card><Flex vertical gap={token.margin}><Caption>Your English level (CEFR)</Caption>{placeholder}</Flex></Card>
  }
  return <Card className="level-card" styles={{ body: { padding: token.padding } }}>
    <Flex gap={token.marginXL} wrap align="center" justify="space-between">
      <Flex vertical gap={token.marginSM} style={{ flex: '1 1 280px', minWidth: 0, maxWidth: 440 }}>
        <Flex align="center" gap={token.marginSM}>
          <Avatar shape="square" size={token.controlHeightLG + token.marginXS}
            style={{ ...semanticTone(token), flexShrink: 0, fontSize: token.fontSizeHeading4, fontWeight: token.fontWeightStrong }}>
            {level.code}
          </Avatar>
          <Flex vertical style={{ minWidth: 0, flex: 1 }}>
            <Typography.Text strong>{level.name}</Typography.Text>
            <Caption>{level.progress}% through · {levelRemaining(level)}</Caption>
          </Flex>
        </Flex>
        <LevelScale level={level} filled={filled} />
      </Flex>
      <Flex gap={token.marginLG} wrap justify="space-around" role="list" aria-label="Skill levels; the overall level is their average"
        style={{ flex: '2 1 420px', minWidth: 0 }}>
        {report.skills.map(skill => <SkillRing key={skill.key} skill={skill} filled={filled} />)}
      </Flex>
    </Flex>
  </Card>
}

export function LevelPlaceholder({ title, description }) {
  return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE}
    description={<Flex vertical gap={4}><Typography.Text>{title}</Typography.Text><Caption>{description}</Caption></Flex>} />
}
