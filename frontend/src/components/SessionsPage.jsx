import { Button, Card, Empty, Flex, Typography } from 'antd'

export default function SessionsPage({ onNewSession }) {
  return <Flex vertical gap="large" className="page-content">
    <Flex justify="space-between" align="center" gap="middle" wrap>
      <Flex vertical gap="small">
        <Typography.Title level={2} className="page-title">Sessions</Typography.Title>
        <Typography.Text type="secondary">Start a new conversation or return to a recent one.</Typography.Text>
      </Flex>
      <Button type="primary" onClick={onNewSession}>New session</Button>
    </Flex>

    <Card>
      <Empty description="No saved sessions yet" />
    </Card>
  </Flex>
}
