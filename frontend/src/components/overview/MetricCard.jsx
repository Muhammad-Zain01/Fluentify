import { ArrowUpOutlined } from '@ant-design/icons'
import { Avatar, Card, Flex, Statistic, Tag, Typography, theme } from 'antd'
import { semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'

function MetricValue({ value, suffix, loading }) {
  const { token } = theme.useToken()
  return <Statistic value={value} loading={loading} suffix={suffix && <Typography.Text type="secondary" style={{ fontSize: token.fontSize }}>{suffix}</Typography.Text>} styles={{ content: { fontWeight: token.fontWeightStrong, lineHeight: 1.2, fontVariantNumeric: 'tabular-nums' } }} />
}

/**
 * Summary number in a card, shared by the dashboard, Sessions and Vocabulary:
 * a small tinted icon and label above the value and a caption.
 * `extra` adds an action to the title row, for example a Retry button.
 */
export default function MetricCard({ title, value, icon, tone = 'primary', caption, suffix, trend, extra, loading = false }) {
  const { token } = theme.useToken()
  const { color, background } = semanticTone(token, tone)
  return <Card className="metric-card">
    <Flex vertical gap={token.marginXS} className="metric-content">
      <Flex justify="space-between" align="center" gap="small">
        <Flex align="center" gap="small" className="metric-title">
          <Avatar shape="square" size={token.controlHeightSM} icon={icon} style={{ color, background, flexShrink: 0, fontSize: token.fontSize }} />
          <Caption>{title}</Caption>
        </Flex>
        {extra}
      </Flex>
      <Flex vertical gap={token.marginXXS}>
        {/* The trend sits beside the value so the title row keeps its width in narrow cards. */}
        <Flex align="center" justify="space-between" gap="small" wrap>
          <MetricValue value={value} suffix={suffix} loading={loading} />
          {trend && <Tag color="success" icon={<ArrowUpOutlined />} style={{ marginInlineEnd: 0 }}>{trend}</Tag>}
        </Flex>
        {caption && <Caption>{caption}</Caption>}
      </Flex>
    </Flex>
  </Card>
}
