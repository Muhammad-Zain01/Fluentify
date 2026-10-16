import { AudioOutlined, DeleteOutlined } from '@ant-design/icons'
import { Avatar, Button, Flex, Popover, Tag, Tooltip, Typography, theme } from 'antd'
import { useNavigate } from 'react-router'
import { paths } from '../../app/paths'
import { performanceMetrics } from '../../features/sessions/performance'
import { formatDuration, formatSessionDate, sessionDate, sessionTitle } from '../../features/sessions/presentation'
import Caption from '../Caption'
import { MetricLine } from '../chat/PerformancePanel'
import DataTable from '../data/DataTable'

// Ant Design preset tag colors for each metric's tone in the live performance panel.
const tagColors = { success: 'success', purple: 'purple', primary: 'processing' }

// Hover card with the same score lines as the live session panel.
function ScoreChart({ scores }) {
  const { token } = theme.useToken()
  return <Flex vertical gap={token.marginSM} style={{ width: 280 }}>
    {performanceMetrics.map(metric => {
      const score = Number.isFinite(scores[metric.key]) ? scores[metric.key] : null
      return <MetricLine key={metric.key} metric={metric} score={score} trailing={score == null
        ? <Caption>—</Caption>
        : <Typography.Text strong style={{ fontVariantNumeric: 'tabular-nums' }}>{score}</Typography.Text>} />
    })}
    <Caption>Latest scores out of 100</Caption>
  </Flex>
}

function SessionScores({ scores }) {
  const { token } = theme.useToken()
  const metrics = performanceMetrics.filter(metric => Number.isFinite(scores?.[metric.key]))
  if (!metrics.length) return <Typography.Text type="secondary" aria-label="Not scored yet">—</Typography.Text>
  const label = metrics.map(metric => `${metric.title} ${scores[metric.key]}`).join(', ')
  return <Popover title="Session scores" content={<ScoreChart scores={scores} />} placement="left">
    <Flex gap={token.marginXXS} wrap role="group" aria-label={label} style={{ display: 'inline-flex' }}>
      {metrics.map(metric => <Tag key={metric.key} bordered={false} color={tagColors[metric.tone]} style={{ marginInlineEnd: 0, fontVariantNumeric: 'tabular-nums' }}>
        {metric.title[0]} {scores[metric.key]}
      </Tag>)}
    </Flex>
  </Popover>
}

export default function SessionsTable({ sessions, toolbar, compact = false, filtered = false, onDelete, deleting = null }) {
  const { token } = theme.useToken()
  const navigate = useNavigate()
  const resumable = session => session.status === 'active'
  const numeric = { fontVariantNumeric: 'tabular-nums' }
  const columns = [
    {
      title: 'Conversation', key: 'title', width: 320, ellipsis: true,
      render: (_, session) => <Flex gap="small" align="center">
        <Avatar shape="square" size={token.controlHeight} icon={<AudioOutlined />} style={{ color: token.colorTextSecondary, background: token.colorFillAlter, flexShrink: 0 }} />
        <Flex vertical className="session-topic">
          <Typography.Text strong ellipsis={{ tooltip: sessionTitle(session) }}>{sessionTitle(session)}</Typography.Text>
          {session.summary
            ? <Caption ellipsis={{ tooltip: session.summary }}>{session.summary}</Caption>
            : <Caption style={numeric}>#{String(session.id).slice(0, 8)}</Caption>}
        </Flex>
      </Flex>,
    },
    {
      title: 'Date', dataIndex: 'created_at', width: 200,
      sorter: (a, b) => (sessionDate(a.created_at)?.getTime() || 0) - (sessionDate(b.created_at)?.getTime() || 0),
      defaultSortOrder: 'descend',
      render: value => {
        const date = formatSessionDate(value)
        return <Flex vertical>
          <Typography.Text style={numeric}>{date.date}</Typography.Text>
          {date.time && <Caption style={numeric}>{date.time}</Caption>}
        </Flex>
      },
    },
    ...(!compact ? [
      { title: 'Scores', key: 'scores', width: 170, render: (_, session) => <SessionScores scores={session.scores} /> },
      { title: 'Duration', dataIndex: 'duration_seconds', width: 130, render: value => Number.isFinite(value) && value >= 0 ? <Typography.Text style={numeric}>{formatDuration(value)}</Typography.Text> : <Typography.Text type="secondary">—</Typography.Text> },
    ] : []),
    ...(onDelete ? [{
      title: '', key: 'actions', width: 56, align: 'center',
      render: (_, session) => <Tooltip title="Delete session">
        <Button type="text" size="small" danger icon={<DeleteOutlined />} aria-label={`Delete ${sessionTitle(session)}`}
          loading={deleting === session.id} disabled={Boolean(deleting)} onClick={() => onDelete(session)} />
      </Tooltip>,
    }] : []),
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
