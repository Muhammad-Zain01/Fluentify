import { Avatar, Card, Flex, Statistic, Typography, theme } from 'antd'

export default function MetricCard({ title, value, icon, tone = 'primary', caption }) {
  const { token } = theme.useToken()
  const tones = {
    primary: [token.colorPrimary, token.colorPrimaryBg],
    success: [token.colorSuccess, token.colorSuccessBg],
    error: [token.colorError, token.colorErrorBg],
    purple: [token.purple, token.purple1],
  }
  const [color, background] = tones[tone] || tones.primary
  return <Card className="metric-card">
    <Flex vertical gap="small" className="metric-content">
      <Flex justify="space-between" align="center" gap="small">
        <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{title}</Typography.Text>
        <Avatar size={token.controlHeightSM} icon={icon} style={{ color, background, flexShrink: 0 }} />
      </Flex>
      <Statistic value={value} styles={{ content: { fontWeight: token.fontWeightStrong, lineHeight: 1.3 } }} />
      <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{caption}</Typography.Text>
    </Flex>
  </Card>
}
