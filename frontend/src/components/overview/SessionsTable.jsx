import { AudioOutlined, CheckCircleOutlined, ClockCircleOutlined, RightOutlined } from '@ant-design/icons'
import { Avatar, Button, Empty, Flex, Table, Tag, Tooltip, Typography, theme } from 'antd'
import { Link, useNavigate } from 'react-router'
import { paths } from '../../app/paths'
import { formatDuration, formatSessionDate, sessionDate, sessionTitle } from '../../features/sessions/presentation'

export function SessionStatus({ status }) {
  return <Tag color={status === 'completed' ? 'success' : 'processing'} icon={status === 'completed' ? <CheckCircleOutlined /> : <ClockCircleOutlined />}>
    {status === 'completed' ? 'Completed' : 'In progress'}
  </Tag>
}

export default function SessionsTable({ sessions, compact = false, filtered = false }) {
  const { token } = theme.useToken()
  const navigate = useNavigate()
  const columns = [
    {
      title: 'Conversation', key: 'title', width: 320,
      render: (_, session) => <Flex gap="small" align="center">
        <Avatar shape="square" size={token.controlHeight} icon={<AudioOutlined />} style={{ color: token.colorPrimary, background: token.colorPrimaryBg, flexShrink: 0 }} />
        <Flex vertical gap={token.marginXXS} className="session-topic">
          <Typography.Text strong>{session.status === 'active'
            ? <Link to={paths.practice(session.id)} style={{ color: token.colorText }}>{sessionTitle(session)}</Link>
            : sessionTitle(session)}</Typography.Text>
        </Flex>
      </Flex>,
    },
    {
      title: 'Date', dataIndex: 'created_at', width: 170,
      sorter: (a, b) => (sessionDate(a.created_at)?.getTime() || 0) - (sessionDate(b.created_at)?.getTime() || 0),
      defaultSortOrder: 'descend',
      render: value => {
        const date = formatSessionDate(value)
        return <Flex vertical gap={token.marginXXS}><Typography.Text>{date.date}</Typography.Text><Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{date.time}</Typography.Text></Flex>
      },
    },
    ...(!compact ? [
      { title: 'Messages', dataIndex: 'message_count', width: 120, align: 'center', sorter: (a, b) => a.message_count - b.message_count, render: value => <Typography.Text>{value ?? 0}</Typography.Text> },
      { title: 'Duration', dataIndex: 'duration_seconds', width: 150, render: value => <Typography.Text type="secondary">{formatDuration(value)}</Typography.Text> },
    ] : []),
    { title: 'Status', dataIndex: 'status', width: 150, render: status => <SessionStatus status={status} /> },
    {
      title: 'Action', key: 'action', width: 110, align: 'right', fixed: 'right',
      render: (_, session) => session.status === 'active'
        ? <Button type="link" size="small" icon={<RightOutlined />} iconPlacement="end" aria-label={`Resume ${sessionTitle(session)}`} onClick={() => navigate(paths.practice(session.id))}>Resume</Button>
        : <Tooltip title="Completed transcripts are not available yet"><Typography.Text type="secondary" aria-label="Transcript unavailable">—</Typography.Text></Tooltip>,
    },
  ]
  return <Table
    rowKey="id" columns={columns} dataSource={sessions} className="sessions-table" size="small"
    scroll={{ x: compact ? 750 : 1020 }}
    pagination={compact ? false : { pageSize: 10, showSizeChanger: false, hideOnSinglePage: true }}
    locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={filtered ? 'No sessions match your filters' : 'No saved sessions yet'} /> }}
  />
}
