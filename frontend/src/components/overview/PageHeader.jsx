import { Flex, Typography, theme } from 'antd'

export default function PageHeader({ title, description, action }) {
  const { token } = theme.useToken()
  return <Flex justify="space-between" align="center" gap="middle" wrap>
    <Flex vertical gap={token.marginXXS} className="overview-heading">
      <Typography.Title level={1} className="page-title">{title}</Typography.Title>
      <Typography.Text type="secondary">{description}</Typography.Text>
    </Flex>
    {action}
  </Flex>
}
