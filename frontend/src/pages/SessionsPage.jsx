import { SearchOutlined } from '@ant-design/icons'
import { App as AntApp, Button, DatePicker, Flex, Grid, Input, theme } from 'antd'
import { useState } from 'react'
import { useLoaderData, useRevalidator, useSearchParams } from 'react-router'
import PageHeader from '../components/overview/PageHeader'
import SessionMetrics from '../components/overview/SessionMetrics'
import SessionsTable from '../components/overview/SessionsTable'
import { deleteSession } from '../features/sessions/api'
import { filterSessions, sessionTitle, summarizeSessions } from '../features/sessions/presentation'
import Caption from '../components/Caption'

export default function SessionsPage() {
  const { sessions, asOf } = useLoaderData()
  const { token } = theme.useToken()
  const mobile = Grid.useBreakpoint().sm === false
  const [searchParams, setSearchParams] = useSearchParams()
  const [dates, setDates] = useState(null)
  const [deleting, setDeleting] = useState(null)
  const { message, modal } = AntApp.useApp()
  const revalidator = useRevalidator()
  const query = searchParams.get('q') || ''
  const filtered = Boolean(query.trim() || dates)
  const visible = filterSessions(sessions, {
    query,
    range: dates ? [dates[0].startOf('day').toDate(), dates[1].endOf('day').toDate()] : null,
  })

  function updateSearch(value) {
    setSearchParams(params => {
      if (value) params.set('q', value)
      else params.delete('q')
      return params
    }, { replace: true })
  }

  function confirmDelete(session) {
    const title = sessionTitle(session)
    modal.confirm({
      title: `Delete “${title}”?`,
      content: 'Its messages and scores will be permanently deleted. What you learned stays in your memory and vocabulary.',
      okText: 'Delete', okButtonProps: { danger: true },
      onOk: async () => {
        setDeleting(session.id)
        try {
          await deleteSession(session.id)
          message.success(`Deleted “${title}”`)
          revalidator.revalidate()
        } catch (error) {
          message.error(error.message || 'The session could not be deleted.')
        } finally {
          setDeleting(null)
        }
      },
    })
  }

  function clearFilters() {
    updateSearch('')
    setDates(null)
  }

  return <Flex vertical gap={token.margin} className="page-content overview-page sessions-page">
    <PageHeader title="Sessions" description="Your conversations, ready to pick up again." />
    <SessionMetrics summary={summarizeSessions(sessions, new Date(asOf))} />
    <SessionsTable sessions={visible} filtered={filtered} onDelete={confirmDelete} deleting={deleting} toolbar={<>
      <Input className="data-table-search" size={mobile ? 'large' : 'middle'} prefix={<SearchOutlined />} placeholder="Search by title or ID…" aria-label="Search saved sessions" allowClear value={query} onChange={event => updateSearch(event.target.value)} />
      <Flex gap="small" wrap className="data-table-toolbar-end">
        {filtered && <Button size={mobile ? 'large' : 'middle'} onClick={clearFilters}>Clear filters</Button>}
        <DatePicker.RangePicker size={mobile ? 'large' : 'middle'} aria-label="Filter by creation date" value={dates} onChange={setDates} className="sessions-date-filter" />
      </Flex>
    </>} />
    <Flex justify="space-between" gap="middle" wrap>
      <Caption>Showing {visible.length} of {sessions.length} saved sessions · Latest 50</Caption>
      <Caption>Select a conversation to pick it up again.</Caption>
    </Flex>
  </Flex>
}
