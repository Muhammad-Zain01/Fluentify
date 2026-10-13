import { PlusOutlined, SearchOutlined } from '@ant-design/icons'
import { App, Button, Card, Flex, Grid, Input, Segmented, Select, Tag, Typography, theme } from 'antd'
import { useEffect, useState } from 'react'
import { useLoaderData, useRevalidator, useSearchParams } from 'react-router'
import PageHeader from '../components/overview/PageHeader'
import VocabularyFormModal from '../components/vocabulary/VocabularyFormModal'
import VocabularyTable from '../components/vocabulary/VocabularyTable'
import { archiveVocabulary, updateVocabulary } from '../features/vocabulary/api'
import { CATEGORIES, CEFR_LEVELS, ITEM_TYPES, PAGE_SIZE } from '../features/vocabulary/presentation'

export default function VocabularyPage() {
  const { items: loaded, total, filters } = useLoaderData()
  const { token } = theme.useToken()
  const { message } = App.useApp()
  const mobile = Grid.useBreakpoint().sm === false
  const revalidator = useRevalidator()
  const [, setSearchParams] = useSearchParams()
  const [items, setItems] = useState(loaded)
  const [pending, setPending] = useState(() => new Set())
  const [editor, setEditor] = useState({ open: false, item: null })
  const [query, setQuery] = useState(filters.search)
  const filtered = filters.status !== 'all' || Boolean(filters.type || filters.category || filters.level || filters.search)
  const size = mobile ? 'large' : 'middle'

  useEffect(() => { setItems(loaded) }, [loaded])

  // Archiving the last item on the last page leaves it empty; step back a page.
  useEffect(() => {
    if (!loaded.length && filters.page > 1) setFilter('page', filters.page - 1)
  // setFilter only writes URL state.
  // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [loaded, filters.page])

  // Debounce typing so the list is not reloaded on every keystroke.
  useEffect(() => {
    if (query.trim() === filters.search) return undefined
    const timer = setTimeout(() => setFilter('q', query.trim()), 300)
    return () => clearTimeout(timer)
  // setFilter only writes URL state; filters.search is the loaded value.
  // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [query, filters.search])

  // Changing any filter returns to the first page; defaults are left out of the URL.
  function setFilter(key, value) {
    setSearchParams(params => {
      if (value && value !== 'all' && value !== 'newest' && !(key === 'page' && value === 1)) params.set(key, String(value))
      else params.delete(key)
      if (key !== 'page') params.delete('page')
      return params
    }, { replace: key !== 'page' })
  }

  function clearFilters() {
    setQuery('')
    setSearchParams({}, { replace: true })
  }

  function setBusy(id, busy) {
    setPending(current => {
      const next = new Set(current)
      if (busy) next.add(id)
      else next.delete(id)
      return next
    })
  }

  async function toggle(item, checked) {
    setBusy(item.id, true)
    setItems(current => current.map(value => value.id === item.id ? { ...value, is_active: checked } : value))
    try {
      await updateVocabulary(item.id, { is_active: checked })
      if (filters.status !== 'all') revalidator.revalidate()
    } catch (error) {
      setItems(current => current.map(value => value.id === item.id ? { ...value, is_active: item.is_active } : value))
      message.error(error.message || 'The change could not be saved.')
    } finally {
      setBusy(item.id, false)
    }
  }

  async function archive(item) {
    try {
      await archiveVocabulary(item.id)
      message.success(`Archived “${item.term}”`)
      revalidator.revalidate()
    } catch (error) {
      message.error(error.message || 'The item could not be archived.')
    }
  }

  function saved(item, edited) {
    setEditor({ open: false, item: null })
    message.success(edited ? `Saved “${item.term}”` : `Added “${item.term}”`)
    revalidator.revalidate()
  }

  const openAdd = () => setEditor({ open: true, item: null })

  return <Flex vertical gap={token.margin} className="page-content overview-page vocabulary-page">
    <PageHeader title="Vocabulary" description="Words and phrases you’re learning. Items you practice show up in your sessions."
      action={<Button type="primary" icon={<PlusOutlined />} onClick={openAdd}>Add vocabulary</Button>} />
    <Card className="sessions-table-card" styles={{ body: { padding: 0 } }}>
      <Flex vertical gap="small" style={{ padding: token.padding }}>
        <Flex justify="space-between" align="center" gap="small">
          <Typography.Title level={4} className="page-title" style={{ fontSize: token.fontSizeLG }}>Your vocabulary</Typography.Title>
          <Tag variant="filled" style={{ marginInlineEnd: 0 }}>{total} {total === 1 ? 'item' : 'items'}</Tag>
        </Flex>
        <Flex wrap gap="small" align="center" className="sessions-filters">
          <Segmented size={size} aria-label="Filter by practice status" value={filters.status} onChange={value => setFilter('status', value)}
            options={[{ value: 'all', label: 'All' }, { value: 'active', label: 'Practicing' }, { value: 'default', label: 'Not practicing' }]} />
          <Select size={size} aria-label="Filter by type" value={filters.type} placeholder="All types" allowClear onChange={value => setFilter('type', value)}
            options={ITEM_TYPES} className="sessions-status-filter" />
          <Select size={size} aria-label="Filter by category" value={filters.category} placeholder="All categories" allowClear onChange={value => setFilter('category', value)}
            options={CATEGORIES} className="vocabulary-category-filter" popupMatchSelectWidth={false} />
          <Select size={size} aria-label="Filter by level" value={filters.level} placeholder="All levels" allowClear onChange={value => setFilter('level', value)}
            options={CEFR_LEVELS.map(value => ({ value, label: value }))} className="vocabulary-level-filter" />
          <Select size={size} aria-label="Sort" value={filters.sort} onChange={value => setFilter('sort', value)}
            options={[{ value: 'newest', label: 'Newest first' }, { value: 'term', label: 'A–Z' }]} className="vocabulary-level-filter" />
          <Input className="sessions-search" size={size} prefix={<SearchOutlined />} placeholder="Search words or definitions…" aria-label="Search vocabulary"
            allowClear value={query} maxLength={120} onChange={event => setQuery(event.target.value)} />
          {filtered && <Button onClick={clearFilters}>Clear filters</Button>}
        </Flex>
      </Flex>
      <VocabularyTable items={items} pending={pending} filtered={filtered} onAdd={openAdd}
        pagination={{ current: filters.page, pageSize: PAGE_SIZE, total, onChange: page => setFilter('page', page) }}
        onEdit={item => setEditor({ open: true, item })} onToggle={(item, checked) => { void toggle(item, checked) }} onArchive={archive} />
    </Card>
    <VocabularyFormModal open={editor.open} item={editor.item} onClose={() => setEditor({ open: false, item: null })} onSaved={saved} />
  </Flex>
}
