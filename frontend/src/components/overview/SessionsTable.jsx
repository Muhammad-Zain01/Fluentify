import { AudioOutlined, RightOutlined } from '@ant-design/icons'
import { Avatar, Badge, Button, Empty, Flex, Table, Tag, Tooltip, Typography, theme } from 'antd'
import { Link, useNavigate } from 'react-router'
import { paths } from '../../app/paths'
import { formatDuration, formatSessionDate, sessionDate, sessionTitle } from '../../features/sessions/presentation'

export function SessionStatus({ status }) {
  const { token } = theme.useToken()
  return <Tag color={status === 'completed' ? 'success' : 'processing'} icon={<Badge color={status === 'completed' ? token.colorSuccess : token.colorPrimary} />}>
    {status === 'completed' ? 'Completed' : 'In progress'}
  </Tag>
}

export default function SessionsTable({ sessions, compact = false, filtered = false }) {
  const { token } = theme.useToken()
  const navigate = useNavigate()
  const columns = [
    {
      title: 'Conversation', key: 'title', width: 280,
      render: (_, session) => <Flex gap="middle" align="center">
        <Avatar shape="square" size={token.controlHeight} icon={<AudioOutlined />} style={{ color: token.colorPrimary, background: token.colorPrimaryBg, flexShrink: 0 }} />
        <Flex vertical gap={token.marginXXS} className="session-topic">
          <Typography.Text strong>{session.status === 'active'
            ? <Link to={paths.practice(session.id)} style={{ color: token.colorText }}>{sessionTitle(session)}</Link>
            : sessionTitle(session)}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>English conversation</Typography.Text>
        </Flex>
      </Flex>,
    },
    {
      title: 'Date', dataIndex: 'created_at', width: 170,
      sorter: (a, b) => (sessionDate(a.created_at)?.getTime() || 0) - (sessionDate(b.created_at)?.getTime() || 0),
      defaultSortOrder: 'descend',
      render: value => {
        const date = formatSessionDate(value)
        return <Flex vertical gap={token.marginXXS}><Typography.Text>{date.date}</Typography.Text><Typography.Text type="secondary">{date.time}</Typography.Text></Flex>
      },
    },
    ...(!compact ? [
      { title: 'Messages', dataIndex: 'message_count', width: 120, sorter: (a, b) => a.message_count - b.message_count },
      { title: 'Duration', dataIndex: 'duration_seconds', width: 150, render: value => <Typography.Text type="secondary">{formatDuration(value)}</Typography.Text> },
    ] : []),
    { title: 'Status', dataIndex: 'status', width: 160, render: status => <SessionStatus status={status} /> },
    {
      title: 'Action', key: 'action', width: 80, align: 'right',
      render: (_, session) => session.status === 'active'
        ? <Tooltip title="Resume conversation"><Button type="text" icon={<RightOutlined />} aria-label={`Resume ${sessionTitle(session)}`} onClick={() => navigate(paths.practice(session.id))} /></Tooltip>
        : <Typography.Text type="secondary">—</Typography.Text>,
    },
  ]
  return <Table
    rowKey="id" columns={columns} dataSource={sessions}
    scroll={{ x: compact ? 740 : 1020 }}
    pagination={compact ? false : { pageSize: 10, showSizeChanger: false, hideOnSinglePage: true }}
    locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={filtered ? 'No sessions match your filters' : 'No saved sessions yet'} /> }}
  />
}
