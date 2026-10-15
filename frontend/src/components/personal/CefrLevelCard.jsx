import { InfoCircleOutlined } from '@ant-design/icons'
import { Avatar, Button, Card, Empty, Flex, Popover, Progress, Typography, theme } from 'antd'
import { CEFR_SCALE, levelRemaining } from '../../features/progress/presentation'
import { semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'

/** Fill for one step of the A1–C2 scale: passed, current (partly) or not reached. */
function stepPercent(index, current, progress) {
  if (index < current) return 100
  return index === current ? progress : 0
}

function ReportDetails({ report }) {
  const { token } = theme.useToken()
  return <Flex vertical gap={token.marginXS} style={{ maxWidth: 360 }}>
    {report.summary && <Typography.Text>{report.summary}</Typography.Text>}
    {report.level_note && <Caption>{report.level_note}</Caption>}
  </Flex>
}

/** The shown CEFR level from the latest report, with the summary on hover. */
export default function CefrLevelCard({ report, placeholder }) {
  const { token } = theme.useToken()
  const level = report?.level
  if (!level) {
    return <Card className="metric-card" style={{ height: '100%' }}>
      <Flex vertical gap={token.margin} style={{ height: '100%' }}>
        <Caption>English level (CEFR)</Caption>
        {placeholder}
      </Flex>
    </Card>
  }
  const current = CEFR_SCALE.findIndex(step => step.code === level.code)
  const nextText = levelRemaining(level, { named: true })
  return <Card className="metric-card" style={{ height: '100%' }}>
    <Flex vertical gap={token.margin}>
      <Flex justify="space-between" align="center" gap="small">
        <Caption>English level (CEFR)</Caption>
        {(report.summary || report.level_note) && <Popover content={<ReportDetails report={report} />} title="This week" placement="bottomRight" trigger={['hover', 'click']}>
          <Button type="text" size="small" icon={<InfoCircleOutlined />} aria-label="Show the report summary">Summary</Button>
        </Popover>}
      </Flex>
      <Flex align="center" gap={token.margin}>
          <Avatar shape="square" size={token.controlHeightLG * 1.5}
            style={{ ...semanticTone(token), flexShrink: 0, fontSize: token.fontSizeHeading3, fontWeight: token.fontWeightStrong }}>
            {level.code}
          </Avatar>
          <Flex vertical gap={token.marginXXS} style={{ minWidth: 0, flex: 1 }}>
            <Typography.Text strong style={{ fontSize: token.fontSizeLG }}>{level.name}</Typography.Text>
            <Caption>{nextText}</Caption>
          </Flex>
      </Flex>
      <Flex vertical gap={token.marginXXS}>
        <Flex justify="space-between" gap="small">
          <Typography.Text style={{ fontSize: token.fontSizeSM }}>{level.progress}% through {level.code}</Typography.Text>
          {level.next_code && <Caption>{100 - level.progress}% left</Caption>}
        </Flex>
        <Progress percent={level.progress} showInfo={false} size={{ height: 8 }} railColor={token.colorFillSecondary}
          aria-label={`${level.progress}% through ${level.code}`} style={{ margin: 0 }} />
      </Flex>
      <Flex gap={token.marginXXS} role="list" aria-label="CEFR levels">
        {CEFR_SCALE.map((step, index) => <Flex vertical key={step.code} gap={token.marginXXS} role="listitem" style={{ flex: 1, minWidth: 0 }}
          aria-label={`${step.code} ${step.name}${index < current ? ', passed' : index === current ? ', current' : ''}`}>
          <Progress percent={stepPercent(index, current, level.progress)} showInfo={false} size={{ height: 4 }} railColor={token.colorFillSecondary}
            strokeColor={index === current ? token.colorPrimary : token.colorPrimaryBorder} style={{ margin: 0 }} aria-hidden="true" />
          <Typography.Text strong={index === current} type={index > current ? 'secondary' : undefined}
            style={{ fontSize: token.fontSizeSM, textAlign: 'center' }}>{step.code}</Typography.Text>
        </Flex>)}
      </Flex>
    </Flex>
  </Card>
}

export function LevelPlaceholder({ title, description, action }) {
  return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} style={{ margin: 'auto' }}
    description={<Flex vertical gap={4}><Typography.Text>{title}</Typography.Text><Caption>{description}</Caption></Flex>}>
    {action}
  </Empty>
}
