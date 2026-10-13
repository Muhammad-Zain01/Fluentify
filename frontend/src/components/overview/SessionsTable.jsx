import { AudioOutlined } from '@ant-design/icons'
import { Avatar, Badge, Empty, Flex, Table, Typography, theme } from 'antd'
import { useNavigate } from 'react-router'
import { paths } from '../../app/paths'
import { formatDuration, formatSessionDate, sessionDate, sessionTitle } from '../../features/sessions/presentation'

export function SessionStatus({ status }) {
  return status === 'completed'
    ? <Badge status="success" text="Completed" />
    : <Badge status="processing" text="In progress" />
}

export default function SessionsTable({ sessions, compact = false, filtered = false }) {
  const { token } = theme.useToken()
  const navigate = useNavigate()
  const resumable = session => session.status === 'active'
  const numeric = { fontVariantNumeric: 'tabular-nums' }
  const columns = [
    {
      title: 'Conversation', key: 'title', width: 320,
      render: (_, session) => <Flex gap="small" align="center">
        <Avatar shape="square" size={token.controlHeight} icon={<AudioOutlined />} style={{ color: token.colorTextSecondary, background: token.colorFillAlter, flexShrink: 0, borderRadius: token.borderRadius }} />
        <Flex vertical className="session-topic">
          <Typography.Text strong>{sessionTitle(session)}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM, ...numeric }}>#{String(session.id).slice(0, 8)}</Typography.Text>
        </Flex>
      </Flex>,
    },
    {
      title: 'Date', dataIndex: 'created_at', width: 200,
      sorter: (a, b) => (sessionDate(a.created_at)?.getTime() || 0) - (sessionDate(b.created_at)?.getTime() || 0),
      defaultSortOrder: 'descend',
      render: value => {
        const date = formatSessionDate(value)
        return <Typography.Text style={numeric}>{date.date} <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>· {date.time}</Typography.Text></Typography.Text>
      },
    },
    ...(!compact ? [
      { title: 'Duration', dataIndex: 'duration_seconds', width: 130, render: value => Number.isFinite(value) && value >= 0 ? <Typography.Text style={numeric}>{formatDuration(value)}</Typography.Text> : <Typography.Text type="secondary">—</Typography.Text> },
    ] : []),
    { title: 'Status', dataIndex: 'status', width: 150, render: status => <SessionStatus status={status} /> },
  ]
  return <Table
    rowKey="id" columns={columns} dataSource={sessions} className="sessions-table" size="middle"
    scroll={{ x: compact ? 600 : 800 }}
    rowClassName={session => resumable(session) ? 'session-row-resumable' : ''}
    onRow={session => {
      if (!resumable(session)) return {}
      const open = () => { void navigate(paths.practice(session.id)) }
      return { onClick: open, tabIndex: 0, role: 'link', 'aria-label': `Resume ${sessionTitle(session)}`,
        onKeyDown: event => { if (event.key === 'Enter') open() } }
    }}
    pagination={compact ? false : { pageSize: 10, showSizeChanger: false, hideOnSinglePage: true }}
    locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={filtered ? 'No sessions match your filters' : 'No saved sessions yet'} /> }}
  />
}
