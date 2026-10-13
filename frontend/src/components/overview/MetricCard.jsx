import { ArrowUpOutlined } from '@ant-design/icons'
import { Avatar, Card, Flex, Statistic, Tag, Typography, theme } from 'antd'
import { semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'

function MetricValue({ value, suffix }) {
  const { token } = theme.useToken()
  return <Statistic value={value} suffix={suffix && <Typography.Text type="secondary" style={{ fontSize: token.fontSize }}>{suffix}</Typography.Text>} styles={{ content: { fontWeight: token.fontWeightStrong, lineHeight: 1.2, fontVariantNumeric: 'tabular-nums' } }} />
}

/**
 * Summary number in a card, shared by the dashboard, Sessions and Vocabulary:
 * a small tinted icon and label above the value, a caption and an optional chart.
 */
export default function MetricCard({ title, value, icon, tone = 'primary', caption, suffix, trend, chart }) {
  const { token } = theme.useToken()
  const { color, background } = semanticTone(token, tone)
  return <Card className="metric-card">
    <Flex vertical gap={token.marginXS} className="metric-content">
      <Flex justify="space-between" align="center" gap="small">
        <Flex align="center" gap="small" className="metric-title">
          <Avatar shape="square" size={token.controlHeightSM} icon={icon} style={{ color, background, flexShrink: 0, fontSize: token.fontSize }} />
          <Caption>{title}</Caption>
        </Flex>
        {trend && <Tag color="success" icon={<ArrowUpOutlined />}>{trend}</Tag>}
      </Flex>
      <Flex justify="space-between" align="flex-end" gap="small">
        <Flex vertical gap={token.marginXXS}>
          <MetricValue value={value} suffix={suffix} />
          {caption && <Caption>{caption}</Caption>}
        </Flex>
        {chart && <div className="metric-chart">{chart}</div>}
      </Flex>
    </Flex>
  </Card>
}
