import { Flex, Typography, theme } from 'antd'
import Caption from '../Caption'

/** A panel's title, a short description below it, and an optional action on the right. */
export default function PanelHeading({ title, description, action }) {
  const { token } = theme.useToken()
  return <Flex justify="space-between" align="flex-start" gap="small" wrap className="dashboard-panel-heading">
    <Flex vertical gap={token.marginXXS} className="dashboard-row-copy">
      <Typography.Title level={4} className="page-title" style={{ fontSize: token.fontSizeLG }}>{title}</Typography.Title>
      {description && <Caption>{description}</Caption>}
    </Flex>
    {action}
  </Flex>
}
