import { PlusOutlined, SearchOutlined } from '@ant-design/icons'
import { Alert, Button, Card, DatePicker, Flex, Grid, Input, Select, Tag, Typography, theme } from 'antd'
import { useState } from 'react'
import { useLoaderData, useSearchParams } from 'react-router'
import PageHeader from '../components/overview/PageHeader'
import SessionMetrics from '../components/overview/SessionMetrics'
import SessionsTable from '../components/overview/SessionsTable'
import { filterSessions, summarizeSessions } from '../features/sessions/presentation'
import { useCreateSession } from '../features/sessions/useCreateSession'

export default function SessionsPage() {
  const { sessions, asOf } = useLoaderData()
  const { token } = theme.useToken()
  const mobile = Grid.useBreakpoint().sm === false
  const [searchParams, setSearchParams] = useSearchParams()
  const [status, setStatus] = useState('all')
  const [dates, setDates] = useState(null)
  const query = searchParams.get('q') || ''
  const { creating, error, startNewSession } = useCreateSession()
  const filtered = Boolean(query.trim() || status !== 'all' || dates)
  const visible = filterSessions(sessions, {
    query, status,
    range: dates ? [dates[0].startOf('day').toDate(), dates[1].endOf('day').toDate()] : null,
  })

  function updateSearch(value) {
    setSearchParams(params => {
      if (value) params.set('q', value)
      else params.delete('q')
      return params
    }, { replace: true })
  }

  function clearFilters() {
    updateSearch('')
    setStatus('all')
    setDates(null)
  }

  return <Flex vertical gap={token.margin} className="page-content overview-page sessions-page">
    <PageHeader title="Sessions" description="Your conversations, ready to pick up again." action={<Button type="primary" aria-label="New session" icon={<PlusOutlined />} loading={creating} onClick={() => { void startNewSession() }}>New session</Button>} />
    <SessionMetrics summary={summarizeSessions(sessions, new Date(asOf))} />
    {error && <Alert type="error" showIcon title={error} />}
    <Card className="sessions-table-card" styles={{ body: { padding: 0 } }}>
      <Flex vertical gap="small" style={{ padding: token.padding }}>
        <Flex justify="space-between" align="center" gap="small">
          <Typography.Title level={4} className="page-title" style={{ fontSize: token.fontSizeLG }}>Saved conversations</Typography.Title>
          <Tag style={{ marginInlineEnd: 0 }}>{visible.length} {visible.length === 1 ? 'session' : 'sessions'}</Tag>
        </Flex>
        <Flex wrap gap="small" align="center" className="sessions-filters">
          <Input className="sessions-search" size={mobile ? 'large' : 'middle'} prefix={<SearchOutlined />} placeholder="Search by title or ID…" aria-label="Search saved sessions" allowClear value={query} onChange={event => updateSearch(event.target.value)} />
          <Select size={mobile ? 'large' : 'middle'} aria-label="Filter by status" value={status} onChange={setStatus} className="sessions-status-filter" options={[{ label: 'All statuses', value: 'all' }, { label: 'In progress', value: 'active' }, { label: 'Completed', value: 'completed' }]} />
          <DatePicker.RangePicker size={mobile ? 'large' : 'middle'} aria-label="Filter by creation date" value={dates} onChange={setDates} className="sessions-date-filter" />
          {filtered && <Button onClick={clearFilters}>Clear filters</Button>}
        </Flex>
      </Flex>
      <SessionsTable sessions={visible} filtered={filtered} />
    </Card>
    <Flex justify="space-between" gap="middle" wrap>
      <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Showing {visible.length} of {sessions.length} saved sessions · Latest 50</Typography.Text>
      <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Resume in-progress conversations. Completed transcripts are not available yet.</Typography.Text>
    </Flex>
  </Flex>
}
