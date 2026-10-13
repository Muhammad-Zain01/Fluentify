import { ArrowUpOutlined } from '@ant-design/icons'
import { Avatar, Card, Flex, Statistic, Typography, theme } from 'antd'
import { semanticTone } from '../../theme/designSystem'

export default function MetricCard({ title, value, icon, tone = 'primary', caption, suffix, trend }) {
  const { token } = theme.useToken()
  const { color, background } = semanticTone(token, tone)
  return <Card className="metric-card">
    <Flex vertical gap={token.marginXS} className="metric-content">
      <Flex justify="space-between" align="center" gap="small">
        <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{title}</Typography.Text>
        <Avatar size={token.controlHeight} icon={icon} style={{ color, background, flexShrink: 0, fontSize: token.fontSizeHeading4 }} />
      </Flex>
      <Flex justify="space-between" align="center" gap="small" wrap>
        <Statistic value={value} suffix={suffix && <Typography.Text type="secondary" style={{ fontSize: token.fontSize }}>{suffix}</Typography.Text>} styles={{ content: { fontWeight: token.fontWeightStrong, lineHeight: 1.3 } }} />
        <Flex vertical align="flex-end" gap={token.marginXXS}>
          {trend && <Typography.Text style={{ color: token.colorSuccess, fontSize: token.fontSizeSM }}><ArrowUpOutlined /> {trend}</Typography.Text>}
          <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{caption}</Typography.Text>
        </Flex>
      </Flex>
    </Flex>
  </Card>
}
