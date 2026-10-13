import { AudioOutlined } from '@ant-design/icons'
import { Avatar, Badge, Flex, Typography, theme } from 'antd'
import { useNavigate } from 'react-router'
import { paths } from '../../app/paths'
import { formatDuration, formatSessionDate, sessionDate, sessionTitle } from '../../features/sessions/presentation'
import Caption from '../Caption'
import DataTable from '../data/DataTable'

export function SessionStatus({ status }) {
  return status === 'completed'
    ? <Badge status="success" text="Completed" />
    : <Badge status="processing" text="In progress" />
}

export default function SessionsTable({ sessions, toolbar, compact = false, filtered = false }) {
  const { token } = theme.useToken()
  const navigate = useNavigate()
  const resumable = session => session.status === 'active'
  const numeric = { fontVariantNumeric: 'tabular-nums' }
  const columns = [
    {
      title: 'Conversation', key: 'title', width: 320,
      render: (_, session) => <Flex gap="small" align="center">
        <Avatar shape="square" size={token.controlHeight} icon={<AudioOutlined />} style={{ color: token.colorTextSecondary, background: token.colorFillAlter, flexShrink: 0 }} />
        <Flex vertical className="session-topic">
          <Typography.Text strong>{sessionTitle(session)}</Typography.Text>
          <Caption style={numeric}>#{String(session.id).slice(0, 8)}</Caption>
        </Flex>
      </Flex>,
    },
    {
      title: 'Date', dataIndex: 'created_at', width: 200,
      sorter: (a, b) => (sessionDate(a.created_at)?.getTime() || 0) - (sessionDate(b.created_at)?.getTime() || 0),
      defaultSortOrder: 'descend',
      render: value => {
        const date = formatSessionDate(value)
        return <Typography.Text style={numeric}>{date.date} <Caption>· {date.time}</Caption></Typography.Text>
      },
    },
    ...(!compact ? [
      { title: 'Duration', dataIndex: 'duration_seconds', width: 130, render: value => Number.isFinite(value) && value >= 0 ? <Typography.Text style={numeric}>{formatDuration(value)}</Typography.Text> : <Typography.Text type="secondary">—</Typography.Text> },
    ] : []),
    { title: 'Status', dataIndex: 'status', width: 150, render: status => <SessionStatus status={status} /> },
  ]
  return <DataTable
    title="Saved conversations" countNoun={['session', 'sessions']} toolbar={toolbar}
    columns={columns} dataSource={sessions} scrollX={compact ? 600 : 800}
    pagination={compact ? false : { pageSize: 10 }}
    onRowClick={session => { void navigate(paths.practice(session.id)) }} isRowClickable={resumable}
    rowRole="link" rowName={sessionTitle} rowLabel={session => `Resume ${sessionTitle(session)}`}
    empty={{ description: filtered ? 'No sessions match your filters' : 'No saved sessions yet' }}
  />
}
