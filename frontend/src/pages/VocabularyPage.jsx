import { DeleteOutlined, FilterOutlined, PauseCircleOutlined, PlayCircleOutlined, PlusOutlined, SearchOutlined } from '@ant-design/icons'
import { App, Badge, Button, Flex, Grid, Input, Popover, Select, Typography, theme } from 'antd'
import { useEffect, useState } from 'react'
import { useLoaderData, useRevalidator, useSearchParams } from 'react-router'
import FilterChips from '../components/data/FilterChips'
import PageHeader from '../components/overview/PageHeader'
import VocabularyFormModal from '../components/vocabulary/VocabularyFormModal'
import { VocabularyMetrics } from '../components/vocabulary/VocabularyInsights'
import VocabularyTable from '../components/vocabulary/VocabularyTable'
import { archiveVocabulary, bulkVocabulary, updateVocabulary } from '../features/vocabulary/api'
import { CATEGORIES, CEFR_LEVELS } from '../features/vocabulary/presentation'
import Caption from '../components/Caption'

const TYPE_CHIPS = [
  { value: 'all', label: 'All' },
  { value: 'word', label: 'Words' },
  { value: 'phrasal_verb', label: 'Phrasal verbs' },
  { value: 'phrase', label: 'Phrases' },
  { value: 'idiom', label: 'Idioms' },
]

// One select for sorting; the column headers sort the same way.
const SORT_OPTIONS = [
  { value: 'created_at:desc', label: 'Newest first' },
  { value: 'created_at:asc', label: 'Oldest first' },
  { value: 'term:asc', label: 'A–Z' },
  { value: 'term:desc', label: 'Z–A' },
  { value: 'cefr_level:desc', label: 'Hardest first' },
  { value: 'cefr_level:asc', label: 'Easiest first' },
]

const STATUS_OPTIONS = [
  { value: 'all', label: 'Any status' },
  { value: 'active', label: 'Practicing' },
  { value: 'default', label: 'Not practicing' },
]

const BULK_MESSAGES = {
  activate: count => `${count} ${count === 1 ? 'item is' : 'items are'} now practiced in sessions`,
  deactivate: count => `Stopped practicing ${count} ${count === 1 ? 'item' : 'items'}`,
  archive: count => `Archived ${count} ${count === 1 ? 'item' : 'items'}`,
}

export default function VocabularyPage() {
  const { page: loaded, stats, filters } = useLoaderData()
  const { token } = theme.useToken()
  const { message, modal } = App.useApp()
  const mobile = Grid.useBreakpoint().sm === false
  const revalidator = useRevalidator()
  const [, setSearchParams] = useSearchParams()
  const [items, setItems] = useState(loaded.items)
  const [pending, setPending] = useState(() => new Set())
  const [selected, setSelected] = useState([])
  const [bulkBusy, setBulkBusy] = useState(null)
  const [editor, setEditor] = useState({ open: false, item: null })
  const [query, setQuery] = useState(filters.search)
  const filtered = filters.status !== 'all' || Boolean(filters.type || filters.category || filters.level || filters.search)
  const moreFilters = (filters.status !== 'all') + Boolean(filters.category) + Boolean(filters.level)
  const size = mobile ? 'large' : 'middle'

  useEffect(() => { setItems(loaded.items) }, [loaded])

  // Archiving the last item on the last page leaves it empty; step back a page.
  useEffect(() => {
    if (!loaded.items.length && filters.page > 1) setParams({ page: filters.page - 1 }, false)
  // setParams only writes URL state.
  // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [loaded, filters.page])

  // Debounce typing so the list is not reloaded on every keystroke.
  useEffect(() => {
    if (query.trim() === filters.search) return undefined
    const timer = setTimeout(() => setParams({ q: query.trim() }), 300)
    return () => clearTimeout(timer)
  // setParams only writes URL state; filters.search is the loaded value.
  // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [query, filters.search])

  // Filters and sorting go back to the first page; empty and default values stay out of the URL.
  function setParams(values, resetPage = true) {
    setSearchParams(params => {
      for (const [key, value] of Object.entries(values)) {
        if (value && value !== 'all' && !(key === 'page' && value === 1)) params.set(key, String(value))
        else params.delete(key)
      }
      if (resetPage) params.delete('page')
      return params
    }, { replace: resetPage })
  }

  function clearFilters() {
    setQuery('')
    setSearchParams(params => {
      for (const key of ['q', 'status', 'type', 'category', 'level', 'page']) params.delete(key)
      return params
    }, { replace: true })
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
      revalidator.revalidate()
    } catch (error) {
      setItems(current => current.map(value => value.id === item.id ? { ...value, is_active: item.is_active } : value))
      message.error(error.message || 'The change could not be saved.')
    } finally {
      setBusy(item.id, false)
    }
  }

  function archive(item) {
    modal.confirm({
      title: `Archive “${item.term}”?`, content: 'It will be removed from your list and sessions.',
      okText: 'Archive', okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await archiveVocabulary(item.id)
          setSelected(current => current.filter(id => id !== item.id))
          message.success(`Archived “${item.term}”`)
          revalidator.revalidate()
        } catch (error) {
          message.error(error.message || 'The item could not be archived.')
        }
      },
    })
  }

  async function runBulk(action) {
    setBulkBusy(action)
    try {
      const result = await bulkVocabulary(action, selected)
      message.success(BULK_MESSAGES[action](result.updated))
      setSelected([])
      revalidator.revalidate()
    } catch (error) {
      message.error(error.message || 'The change could not be saved.')
    } finally {
      setBulkBusy(null)
    }
  }

  function confirmBulkArchive() {
    modal.confirm({
      title: `Archive ${selected.length} ${selected.length === 1 ? 'item' : 'items'}?`,
      content: 'They will be removed from your list and sessions.',
      okText: 'Archive', okButtonProps: { danger: true }, onOk: () => runBulk('archive'),
    })
  }

  function saved(item, edited) {
    setEditor({ open: false, item: null })
    message.success(edited ? `Saved “${item.term}”` : `Added “${item.term}”`)
    revalidator.revalidate()
  }

  const openAdd = () => setEditor({ open: true, item: null })

  const filterPanel = <Flex vertical gap={token.marginSM} style={{ width: 240 }}>
    <Flex vertical gap={token.marginXXS}>
      <Typography.Text>Category</Typography.Text>
      <Select aria-label="Filter by category" value={filters.category} placeholder="All categories" allowClear onChange={value => setParams({ category: value })} options={CATEGORIES} />
    </Flex>
    <Flex vertical gap={token.marginXXS}>
      <Typography.Text>Level</Typography.Text>
      <Select aria-label="Filter by level" value={filters.level} placeholder="All levels" allowClear onChange={value => setParams({ level: value })} options={CEFR_LEVELS.map(value => ({ value, label: value }))} />
    </Flex>
    <Flex vertical gap={token.marginXXS}>
      <Typography.Text>Practice</Typography.Text>
      <Select aria-label="Filter by practice status" value={filters.status} onChange={value => setParams({ status: value })} options={STATUS_OPTIONS} />
    </Flex>
    {filtered && <Button onClick={clearFilters}>Clear all filters</Button>}
  </Flex>

  const toolbar = <>
    <Input className="data-table-search" size="large" prefix={<SearchOutlined />} placeholder="Search words or phrases…" aria-label="Search vocabulary"
      allowClear value={query} maxLength={120} onChange={event => setQuery(event.target.value)} />
    <FilterChips label="Filter by type" size={size} options={TYPE_CHIPS} value={filters.type || 'all'} onChange={value => setParams({ type: value })} />
    <Flex gap="small" className="data-table-toolbar-end">
      <Popover content={filterPanel} trigger="click" placement="bottomRight" title="More filters">
        <Badge count={moreFilters} size="small">
          <Button size={size} shape="round" icon={<FilterOutlined />}>Filters</Button>
        </Badge>
      </Popover>
      <Select size={size} aria-label="Sort vocabulary" value={`${filters.sort}:${filters.order}`} className="data-table-sort"
        onChange={value => { const [sort, order] = value.split(':'); setParams({ sort, order }) }}
        options={SORT_OPTIONS} popupMatchSelectWidth={false} />
    </Flex>
  </>

  const bulkActions = <>
    <Button size="small" icon={<PlayCircleOutlined />} loading={bulkBusy === 'activate'} disabled={Boolean(bulkBusy)} onClick={() => { void runBulk('activate') }}>Practice</Button>
    <Button size="small" icon={<PauseCircleOutlined />} loading={bulkBusy === 'deactivate'} disabled={Boolean(bulkBusy)} onClick={() => { void runBulk('deactivate') }}>Stop practicing</Button>
    <Button size="small" danger icon={<DeleteOutlined />} loading={bulkBusy === 'archive'} disabled={Boolean(bulkBusy)} onClick={confirmBulkArchive}>Archive</Button>
  </>

  return <Flex vertical gap={token.margin} className="page-content overview-page vocabulary-page">
    <PageHeader title="Vocabulary" description="Track the words and phrases you’re learning. Items you practice show up in your sessions."
      action={<Button type="primary" icon={<PlusOutlined />} onClick={openAdd}>Add vocabulary</Button>} />
    <VocabularyMetrics stats={stats} />
    <VocabularyTable
      page={{ ...loaded, items }} filters={filters} toolbar={toolbar} pending={pending} filtered={filtered}
      selection={{ selectedKeys: selected, onChange: setSelected, actions: bulkActions }}
      onSort={(sort, order) => setParams({ sort, order })} onPage={page => setParams({ page }, false)}
      onEdit={item => setEditor({ open: true, item })} onToggle={(item, checked) => { void toggle(item, checked) }}
      onArchive={archive} onAdd={openAdd} />
    {!stats && <Caption>Vocabulary summaries are unavailable right now.</Caption>}
    <VocabularyFormModal open={editor.open} item={editor.item} onClose={() => setEditor({ open: false, item: null })} onSaved={saved} />
  </Flex>
}
