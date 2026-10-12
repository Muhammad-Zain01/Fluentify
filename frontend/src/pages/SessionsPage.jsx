import { Alert, Button, Card, Divider, Empty, Flex, Typography } from 'antd'
import { Link, useLoaderData } from 'react-router'
import { paths } from '../app/paths'
import { useCreateSession } from '../features/sessions/useCreateSession'

function sessionDescription(session) {
  const messageLabel = `${session.message_count} message${session.message_count === 1 ? '' : 's'}`
  return `${session.status} · ${messageLabel}`
}

export default function SessionsPage() {
  const sessions = useLoaderData()
  const { creating, error, startNewSession } = useCreateSession()
  return <Flex vertical gap="large" className="page-content">
    <Flex justify="space-between" align="center" gap="middle" wrap>
      <Flex vertical gap="small">
        <Typography.Title level={2} className="page-title">Sessions</Typography.Title>
        <Typography.Text type="secondary">Start a new conversation or review a recent one.</Typography.Text>
      </Flex>
      <Button type="primary" loading={creating} onClick={() => { void startNewSession() }}>New session</Button>
    </Flex>

    {error && <Alert type="error" showIcon title={error} />}
    {(!error || sessions.length > 0) && <Card>
      {sessions.length === 0 ? <Empty description="No saved sessions yet" /> : (
        <Flex vertical role="list" aria-label="Saved sessions">
          {sessions.map((session, index) => <Flex vertical key={session.id} role="listitem">
            {index > 0 && <Divider />}
            <Typography.Text strong>{session.status === 'active'
              ? <Link to={paths.practice(session.id)}>{session.title || 'Untitled session'}</Link>
              : session.title || 'Untitled session'}</Typography.Text>
            <Typography.Text type="secondary">{sessionDescription(session)}</Typography.Text>
          </Flex>)}
        </Flex>
      )}
    </Card>}
  </Flex>
}
