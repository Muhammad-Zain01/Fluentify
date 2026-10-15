import { Avatar, Card, Flex, Progress, Typography, theme } from 'antd'
import { CEFR_LEVELS } from '../../features/personal/cefr'
import { semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'
import PreviewTag from './PreviewTag'

/** Fill for one step of the A1–C2 scale: finished, current (partly) or not reached. */
function stepPercent(index, level) {
  if (index < level.index) return 100
  return index === level.index ? level.progress : 0
}

export default function CefrLevelCard({ level, preview = false }) {
  const { token } = theme.useToken()
  const tone = semanticTone(token)
  const nextText = level.next
    ? `${level.pointsToNext} points to ${level.next.code} ${level.next.name}`
    : 'Top level reached'
  return <Card className="metric-card" style={{ height: '100%' }}>
    <Flex vertical gap={token.margin}>
      <Flex justify="space-between" align="center" gap="small">
        <Caption>English level (CEFR)</Caption>
        {preview && <PreviewTag />}
      </Flex>
      <Flex align="center" gap={token.margin}>
        <Avatar shape="square" size={token.controlHeightLG * 1.5} style={{ ...tone, flexShrink: 0, fontSize: token.fontSizeHeading3, fontWeight: token.fontWeightStrong }}>
          {level.code}
        </Avatar>
        <Flex vertical gap={token.marginXXS} style={{ minWidth: 0, flex: 1 }}>
          <Typography.Text strong style={{ fontSize: token.fontSizeLG }}>{level.name}</Typography.Text>
          <Caption>Score {level.score} / 100 · {nextText}</Caption>
        </Flex>
      </Flex>
      <Flex vertical gap={token.marginXXS}>
        <Flex justify="space-between" gap="small">
          <Typography.Text style={{ fontSize: token.fontSizeSM }}>{level.progress}% through {level.code}</Typography.Text>
          {level.next && <Caption>{100 - level.progress}% left</Caption>}
        </Flex>
        <Progress percent={level.progress} showInfo={false} size={{ height: 8 }} railColor={token.colorFillSecondary}
          aria-label={`${level.progress}% through ${level.code}`} style={{ margin: 0 }} />
      </Flex>
      <Flex gap={token.marginXXS} role="list" aria-label="CEFR levels">
        {CEFR_LEVELS.map((step, index) => <Flex vertical key={step.code} gap={token.marginXXS} role="listitem" style={{ flex: 1, minWidth: 0 }}
          aria-label={`${step.code} ${step.name}${index < level.index ? ', passed' : index === level.index ? ', current' : ''}`}>
          <Progress percent={stepPercent(index, level)} showInfo={false} size={{ height: 4 }} railColor={token.colorFillSecondary}
            strokeColor={index === level.index ? token.colorPrimary : token.colorPrimaryBorder} style={{ margin: 0 }} aria-hidden="true" />
          <Typography.Text strong={index === level.index} type={index > level.index ? 'secondary' : undefined}
            style={{ fontSize: token.fontSizeSM, textAlign: 'center' }}>{step.code}</Typography.Text>
        </Flex>)}
      </Flex>
    </Flex>
  </Card>
}
