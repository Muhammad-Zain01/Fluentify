import { Flex, Typography } from 'antd'

export default function PageHeader({ title, description, action }) {
  return <Flex justify="space-between" align="center" gap="middle" wrap>
    <Flex vertical gap="small" className="overview-heading">
      <Typography.Title level={1} className="page-title">{title}</Typography.Title>
      <Typography.Text type="secondary">{description}</Typography.Text>
    </Flex>
    {action}
  </Flex>
}
