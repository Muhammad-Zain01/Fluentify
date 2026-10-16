import { AppstoreOutlined, IssuesCloseOutlined, SearchOutlined, UserOutlined } from '@ant-design/icons'
import { App, Alert, Badge, Button, Col, Flex, Grid, Input, Row, theme } from 'antd'
import { useState } from 'react'
import { useLoaderData, useRevalidator, useSearchParams } from 'react-router'
import CanvasSegmented from '../components/CanvasSegmented'
import Caption from '../components/Caption'
import { GoalsAndPlans, TopMistakes } from '../components/memory/MemoryHighlights'
import { MemoryBreakdown, MemoryMetrics } from '../components/memory/MemoryInsights'
import MemoryEditModal from '../components/memory/MemoryEditModal'
import MistakeGroupList from '../components/memory/MistakeGroupList'
import PersonalMemoryList from '../components/memory/PersonalMemoryList'
import PageHeader from '../components/overview/PageHeader'
import { deleteMistakeGroup, deletePersonalMemory } from '../features/memory/api'
import { arrangeMistakes, filterMemories, MEMORY_SECTIONS, memoryStats, MISTAKE_CATEGORIES } from '../features/memory/presentation'
import { semanticTone } from '../theme/designSystem'

const TABS = ['overview', 'about', 'mistakes']
const KIND_OPTIONS = [{ value: 'all', label: 'All' }, ...MEMORY_SECTIONS.map(({ kind, short }) => ({ value: kind, label: short }))]
const CATEGORY_OPTIONS = [{ value: 'all', label: 'All' }, ...MISTAKE_CATEGORIES.map(({ value, label }) => ({ value, label }))]
const SORT_OPTIONS = [{ value: 'frequent', label: 'Most frequent' }, { value: 'recent', label: 'Most recent' }]

function LoadError({ error, retrying, onRetry }) {
  return <Alert type="error" showIcon title={error} action={<Button size="small" loading={retrying} onClick={onRetry}>Retry</Button>} />
}

/** A section's name with its count in a pill, tinted while the section is open. */
function SectionLabel({ label, count, active }) {
  const { token } = theme.useToken()
  const { color, background } = active
    ? { color: token.colorTextLightSolid, background: token.colorPrimary }
    : semanticTone(token, 'neutral')
  return <>
    {label}
    {count != null && <Badge count={count} showZero overflowCount={999} color={background}
      style={{ color, boxShadow: 'none', marginInlineStart: token.marginXS, fontWeight: token.fontWeightStrong, fontVariantNumeric: 'tabular-nums' }} />}
  </>
}

function MoreNotShown({ page }) {
  return page.total > page.items.length ? <Caption>Showing the first {page.items.length} of {page.total}.</Caption> : null
}

export default function MemoryPage() {
  const { personal, mistakes } = useLoaderData()
  const { token } = theme.useToken()
  const { message, modal } = App.useApp()
  const mobile = Grid.useBreakpoint().sm === false
  const revalidator = useRevalidator()
  const [searchParams, setSearchParams] = useSearchParams()
  const [editing, setEditing] = useState(null)
  const [pending, setPending] = useState(() => new Set())
  const [kind, setKind] = useState('all')
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('all')
  const [sort, setSort] = useState('frequent')
  const retry = () => revalidator.revalidate()
  const tab = TABS.includes(searchParams.get('tab')) ? searchParams.get('tab') : 'overview'
  const retrying = revalidator.state === 'loading'
  const size = mobile ? 'large' : 'middle'
  const memories = personal.page?.items ?? []
  const groups = mistakes.page?.items ?? []
  const stats = memoryStats(memories, groups)
  const loadErrors = [personal.error, mistakes.error].filter(Boolean)

  function selectTab(key) {
    setSearchParams(params => {
      if (key === 'overview') params.delete('tab')
      else params.set('tab', key)
      return params
    }, { replace: true })
  }

  function setBusy(id, value) {
    setPending(current => {
      const next = new Set(current)
      if (value) next.add(id)
      else next.delete(id)
      return next
    })
  }

  function confirmForget({ id, title, content, remove, done }) {
    modal.confirm({
      title, content, okText: 'Forget', okButtonProps: { danger: true },
      onOk: async () => {
        setBusy(id, true)
        try {
          await remove(id)
          message.success(done)
          revalidator.revalidate()
        } catch (error) {
          message.error(error.message || 'This could not be removed.')
        } finally {
          setBusy(id, false)
        }
      },
    })
  }

  const forgetMemory = item => confirmForget({
    id: item.id, remove: deletePersonalMemory, done: `Forgot “${item.label}”`,
    title: `Forget “${item.label}”?`, content: 'Mira will stop using it. It can be remembered again if you mention it in a later session.',
  })

  const forgetGroup = group => confirmForget({
    id: group.id, remove: deleteMistakeGroup, done: `Forgot ${group.label}`,
    title: `Forget ${group.label}?`, content: 'Its count and examples are removed. New mistakes of this kind will start a new count.',
  })

  function saved(item) {
    setEditing(null)
    message.success(`Saved “${item.label}”`)
    revalidator.revalidate()
  }

  const items = [
    {
      key: 'overview',
      name: 'Overview',
      icon: mobile ? null : <AppstoreOutlined />,
      label: <SectionLabel label="Overview" />,
      children: loadErrors.length
        ? <LoadError error={loadErrors[0]} retrying={retrying} onRetry={retry} />
        : <Row gutter={[token.margin, token.margin]}>
          <Col span={24}><MemoryBreakdown stats={stats} /></Col>
          <Col xs={24} xl={12}><TopMistakes groups={groups} onShowAll={() => selectTab('mistakes')} /></Col>
          <Col xs={24} xl={12}><GoalsAndPlans memories={memories} onShowAll={() => selectTab('about')} /></Col>
        </Row>,
    },
    {
      key: 'about',
      name: 'About you',
      icon: mobile ? null : <UserOutlined />,
      label: <SectionLabel label="About you" count={personal.page?.total} active={tab === 'about'} />,
      children: personal.error
        ? <LoadError error={personal.error} retrying={retrying} onRetry={retry} />
        : <Flex vertical gap={token.margin}>
          <Flex justify="space-between" align="center" gap="small" wrap>
            <CanvasSegmented size={size} aria-label="Filter memories by type" options={KIND_OPTIONS} value={kind} onChange={setKind} />
            <Input size={size} allowClear prefix={<SearchOutlined />} placeholder="Search memories" aria-label="Search memories"
              value={query} onChange={event => setQuery(event.target.value)} style={{ width: 280, maxWidth: '100%' }} />
          </Flex>
          <PersonalMemoryList items={filterMemories(memories, { kind, query })} pending={pending} onEdit={setEditing} onDelete={forgetMemory}
            filtered={kind !== 'all' || Boolean(query.trim())} />
          <MoreNotShown page={personal.page} />
        </Flex>,
    },
    {
      key: 'mistakes',
      name: 'Mistakes',
      icon: mobile ? null : <IssuesCloseOutlined />,
      label: <SectionLabel label="Mistakes" count={mistakes.page?.total} active={tab === 'mistakes'} />,
      children: mistakes.error
        ? <LoadError error={mistakes.error} retrying={retrying} onRetry={retry} />
        : <Flex vertical gap={token.margin}>
          <Flex justify="space-between" align="center" gap="small" wrap>
            <CanvasSegmented size={size} aria-label="Filter mistakes by category" options={CATEGORY_OPTIONS} value={category} onChange={setCategory} />
            <CanvasSegmented size={size} aria-label="Sort mistakes" options={SORT_OPTIONS} value={sort} onChange={setSort} />
          </Flex>
          <MistakeGroupList groups={arrangeMistakes(groups, { category, sort })} pending={pending} onDelete={forgetGroup} filtered={category !== 'all'} />
          <MoreNotShown page={mistakes.page} />
        </Flex>,
    },
  ]

  const section = items.find(item => item.key === tab)

  return <Flex vertical gap={token.margin} className="page-content overview-page memory-page">
    <PageHeader title="Memory" description="What Mira remembers about you and your mistakes, used to personalise every session." />
    <MemoryMetrics stats={stats} />
    {/* Sized to its labels so the counts never truncate on phones. */}
    <CanvasSegmented aria-label="Memory sections" value={tab} onChange={selectTab}
      options={items.map(({ key, icon, label }) => ({ value: key, icon, label }))} style={{ alignSelf: 'flex-start', maxWidth: '100%' }} />
    <section aria-label={section.name}>{section.children}</section>
    <MemoryEditModal item={editing} onClose={() => setEditing(null)} onSaved={saved} />
  </Flex>
}
