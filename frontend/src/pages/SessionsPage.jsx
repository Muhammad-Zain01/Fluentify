import { SearchOutlined } from '@ant-design/icons'
import { Button, DatePicker, Flex, Grid, Input, Segmented, theme } from 'antd'
import { useState } from 'react'
import { useLoaderData, useSearchParams } from 'react-router'
import PageHeader from '../components/overview/PageHeader'
import SessionMetrics from '../components/overview/SessionMetrics'
import SessionsTable from '../components/overview/SessionsTable'
import { filterSessions, summarizeSessions } from '../features/sessions/presentation'
import Caption from '../components/Caption'

export default function SessionsPage() {
  const { sessions, asOf } = useLoaderData()
  const { token } = theme.useToken()
  const mobile = Grid.useBreakpoint().sm === false
  const [searchParams, setSearchParams] = useSearchParams()
  const [status, setStatus] = useState('all')
  const [dates, setDates] = useState(null)
  const query = searchParams.get('q') || ''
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
    <PageHeader title="Sessions" description="Your conversations, ready to pick up again." />
    <SessionMetrics summary={summarizeSessions(sessions, new Date(asOf))} />
    <SessionsTable sessions={visible} filtered={filtered} toolbar={<>
      <Input className="data-table-search" size={mobile ? 'large' : 'middle'} prefix={<SearchOutlined />} placeholder="Search by title or ID…" aria-label="Search saved sessions" allowClear value={query} onChange={event => updateSearch(event.target.value)} />
      <Segmented size={mobile ? 'large' : 'middle'} aria-label="Filter by status" value={status} onChange={setStatus} className="data-table-chips" options={[{ label: 'All', value: 'all' }, { label: 'In progress', value: 'active' }, { label: 'Completed', value: 'completed' }]} />
      <Flex gap="small" wrap className="data-table-toolbar-end">
        {filtered && <Button size={mobile ? 'large' : 'middle'} onClick={clearFilters}>Clear filters</Button>}
        <DatePicker.RangePicker size={mobile ? 'large' : 'middle'} aria-label="Filter by creation date" value={dates} onChange={setDates} className="sessions-date-filter" />
      </Flex>
    </>} />
    <Flex justify="space-between" gap="middle" wrap>
      <Caption>Showing {visible.length} of {sessions.length} saved sessions · Latest 50</Caption>
      <Caption>Resume in-progress conversations. Completed transcripts are not available yet.</Caption>
    </Flex>
  </Flex>
}
