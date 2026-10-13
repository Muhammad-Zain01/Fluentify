import { ArrowUpOutlined } from '@ant-design/icons'
import { Avatar, Card, Flex, Statistic, Tag, Typography, theme } from 'antd'
import { useCountUp } from '../../lib/motion'
import { semanticTone } from '../../theme/designSystem'

export default function MetricCard({ title, value, icon, tone = 'primary', caption, suffix, trend, chart }) {
  const { token } = theme.useToken()
  const { color, background } = semanticTone(token, tone)
  const counted = useCountUp(typeof value === 'number' ? value : 0)
  return <Card className="metric-card">
    <Flex vertical gap={token.marginXS} className="metric-content">
      <Flex justify="space-between" align="center" gap="small">
        <Flex align="center" gap="small" className="metric-title">
          <Avatar shape="square" size={token.controlHeightSM} icon={icon} style={{ color, background, flexShrink: 0, fontSize: token.fontSize, borderRadius: token.borderRadius }} />
          <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{title}</Typography.Text>
        </Flex>
        {trend && <Tag variant="filled" color="success" icon={<ArrowUpOutlined />} style={{ marginInlineEnd: 0 }}>{trend}</Tag>}
      </Flex>
      <Flex justify="space-between" align="flex-end" gap="small">
        <Flex vertical gap={token.marginXXS}>
          <Statistic value={typeof value === 'number' ? counted : value} suffix={suffix && <Typography.Text type="secondary" style={{ fontSize: token.fontSize }}>{suffix}</Typography.Text>} styles={{ content: { fontWeight: token.fontWeightStrong, lineHeight: 1.2, fontVariantNumeric: 'tabular-nums' } }} />
          {caption && <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{caption}</Typography.Text>}
        </Flex>
        {chart && <div className="metric-chart">{chart}</div>}
      </Flex>
    </Flex>
  </Card>
}
