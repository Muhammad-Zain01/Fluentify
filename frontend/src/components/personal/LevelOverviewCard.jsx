import { InfoCircleOutlined } from '@ant-design/icons'
import { Avatar, Button, Card, Empty, Flex, Popover, Progress, Tooltip, Typography, theme } from 'antd'
import { Fragment, useEffect, useState } from 'react'
import { CEFR_SCALE, changeLabel, levelRemaining, SKILL_TONES, skillInsights } from '../../features/progress/presentation'
import { semanticTone, toneGradient } from '../../theme/designSystem'
import Caption from '../Caption'

const RING_SIZE = 56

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

function ReportDetails({ report }) {
  const { token } = theme.useToken()
  return <Flex vertical gap={token.marginXS} style={{ maxWidth: 380 }}>
    {report.summary && <Typography.Text>{report.summary}</Typography.Text>}
    {report.level_note && <Caption>{report.level_note}</Caption>}
  </Flex>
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
          strokeColor={index === current ? toneGradient(token) : token.colorPrimaryBorder} style={{ margin: 0 }} aria-hidden="true" />
        <Typography.Text type={index === current ? undefined : 'secondary'} strong={index === current}
          style={{ fontSize: token.fontSizeSM, lineHeight: 1.4, textAlign: 'center' }}>{step.code}</Typography.Text>
      </Flex>
    })}
  </Flex>
}

/** "Held back by Naturalness, Fluency · Strongest Vocabulary" in one quiet line. */
function Insights({ skills, level }) {
  const { token } = theme.useToken()
  const { heldBack, strongest } = skillInsights(skills, level)
  if (!heldBack.length && !strongest) return null
  const name = skill => <Typography.Text key={skill.key} style={{ fontSize: token.fontSizeSM, color: semanticTone(token, SKILL_TONES[skill.key]).color }}>
    {skill.label}
  </Typography.Text>
  return <Caption>
    {heldBack.length > 0 && <>Held back by {heldBack.map((skill, index) => <Fragment key={skill.key}>{index > 0 && ', '}{name(skill)}</Fragment>)}</>}
    {heldBack.length > 0 && strongest && ' · '}
    {strongest && <>Strongest {name(strongest)}</>}
  </Caption>
}

/** One skill as a ring: its level in the middle, progress through that level around it. */
function SkillRing({ skill, filled }) {
  const { token } = theme.useToken()
  const tone = SKILL_TONES[skill.key] || 'primary'
  const level = skill.level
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
        strokeColor={toneGradient(token, tone)} railColor={token.colorFillSecondary}
        format={() => <span style={{ fontSize: token.fontSize, fontWeight: token.fontWeightStrong, color: semanticTone(token, tone).color }}>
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
  return <Card className="level-card" styles={{ body: { padding: token.padding } }}
    style={{ background: `linear-gradient(120deg, ${token.colorPrimaryBg} 0%, ${token.colorBgContainer} 42%)` }}>
    <Flex gap={token.marginXL} wrap align="center" justify="space-between">
      <Flex vertical gap={token.marginSM} style={{ flex: '1 1 280px', minWidth: 0, maxWidth: 440 }}>
        <Flex align="center" gap={token.marginSM}>
          <Avatar shape="square" size={token.controlHeightLG + token.marginXS}
            style={{ flexShrink: 0, fontSize: token.fontSizeHeading4, fontWeight: token.fontWeightStrong, color: token.colorWhite,
              background: `linear-gradient(135deg, ${token.colorPrimary}, ${token.purple5})` }}>
            {level.code}
          </Avatar>
          <Flex vertical style={{ minWidth: 0, flex: 1 }}>
            <Typography.Text strong>{level.name}</Typography.Text>
            <Caption>{level.progress}% through · {levelRemaining(level)}</Caption>
          </Flex>
          {(report.summary || report.level_note) && <Popover content={<ReportDetails report={report} />} title="This week" placement="bottomRight" trigger={['hover', 'click']}>
            <Button type="text" size="small" icon={<InfoCircleOutlined />} aria-label="Show the report summary" />
          </Popover>}
        </Flex>
        <LevelScale level={level} filled={filled} />
        <Insights skills={report.skills} level={level} />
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
