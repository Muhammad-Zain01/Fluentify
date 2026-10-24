import { BulbFilled, BulbOutlined, CheckCircleFilled, PlusOutlined, ReloadOutlined, StarFilled, StarOutlined } from '@ant-design/icons'
import { Alert, App, Button, Card, Empty, Flex, Skeleton, Tooltip, Typography, theme } from 'antd'
import { useState } from 'react'
import { Link } from 'react-router'
import { paths } from '../../app/paths'
import { updateVocabulary } from '../../features/vocabulary/api'
import { highlightParts, typeLabel } from '../../features/vocabulary/presentation'
import { useActiveVocabulary } from '../../features/vocabulary/useActiveVocabulary'
import PronounceButton from '../vocabulary/PronounceButton'
import Caption from '../Caption'

function kindLabel(item) {
  return item.part_of_speech || typeLabel(item.item_type).toLowerCase()
}

/** One line of small secondary text; the full text shows on hover. */
function OneLine({ children }) {
  const { token } = theme.useToken()
  return <Typography.Paragraph type="secondary" ellipsis={{ rows: 1, tooltip: children }}
    style={{ margin: 0, fontSize: token.fontSizeSM }}>{children}</Typography.Paragraph>
}

/** A sentence the learner could say next, with the suggested word highlighted. */
function SayExample({ text, term }) {
  const { token } = theme.useToken()
  return <Typography.Text style={{ fontSize: token.fontSizeSM }}>
    “{highlightParts(text, term).map((part, index) => part.match
      ? <Typography.Text key={index} strong style={{ fontSize: 'inherit', color: token.colorPrimary }}>{part.text}</Typography.Text>
      : <span key={index}>{part.text}</span>)}”
  </Typography.Text>
}

/** A small icon-only button with a tooltip, sized to sit in a line of text. */
function IconToggle({ title, label, icon, color, ...props }) {
  return <Tooltip title={title}>
    <Button type="text" size="small" icon={icon} aria-label={label} style={{ color, flexShrink: 0 }} {...props} />
  </Tooltip>
}

/**
 * Two lines per word: the term with its actions, then its meaning. Suggested words
 * can also show an example, hidden until asked for so the learner tries first.
 */
function WordRow({ item, practising, busy, onToggle, withExample }) {
  const { token } = theme.useToken()
  const [open, setOpen] = useState(false)
  const example = withExample && item.example
  return <Flex vertical role="listitem" className="vocabulary-row">
    <Flex align="center" gap={token.marginXXS}>
      <Flex align="baseline" gap={token.marginXS} style={{ minWidth: 0, flex: 1 }}>
        <Typography.Text strong ellipsis={{ tooltip: item.term }} style={{ minWidth: 0 }}>{item.term}</Typography.Text>
        <Caption style={{ flexShrink: 0 }}>{kindLabel(item)}</Caption>
        {item.used && <Tooltip title="You used this word">
          <CheckCircleFilled role="img" aria-label="Used" style={{ color: token.colorSuccess, alignSelf: 'center' }} />
        </Tooltip>}
      </Flex>
      <PronounceButton term={item.term} />
      {example && <IconToggle title={open ? 'Hide example' : 'Show an example'} label={`Example for ${item.term}`}
        icon={open ? <BulbFilled /> : <BulbOutlined />} color={open ? token.colorWarning : token.colorTextSecondary}
        aria-expanded={open} onClick={() => setOpen(value => !value)} />}
      <IconToggle title={practising ? 'Practising · click to stop' : 'Add to practising'}
        label={practising ? `Stop practising ${item.term}` : `Practise ${item.term}`}
        icon={practising ? <StarFilled /> : <StarOutlined />} color={practising ? token.colorWarning : token.colorTextSecondary}
        aria-pressed={practising} loading={busy} onClick={() => onToggle(item, !practising)} />
    </Flex>
    <OneLine>{item.definition}</OneLine>
    {example && open && <SayExample text={item.example} term={item.term} />}
  </Flex>
}

function WordList({ label, children }) {
  const { token } = theme.useToken()
  return <Flex vertical gap={token.marginXS} role="list" aria-label={label}>{children}</Flex>
}

/**
 * The session's vocabulary: words suggested for the learner's next reply, and the
 * words they chose to practise. Any suggested word can be added to practice.
 */
export default function KeyVocabulary({ styles, suggestions, onRegenerate, regenerating = false, canRegenerate = false, notice }) {
  const { token } = theme.useToken()
  const { message } = App.useApp()
  const practice = useActiveVocabulary()
  const [chosenTab, setChosenTab] = useState(null)
  const [pending, setPending] = useState(() => new Set())
  // Changes made here show at once, before the practice list reloads.
  const [changed, setChanged] = useState(() => new Map())
  const suggested = suggestions?.items ?? []
  const tab = chosenTab ?? (suggested.length ? 'suggested' : 'practising')
  const practisingIds = new Set(practice.items.map(item => item.id))
  const isPractising = item => changed.get(item.id) ?? practisingIds.has(item.id)

  async function toggle(item, value) {
    setPending(current => new Set(current).add(item.id))
    try {
      await updateVocabulary(item.id, { is_active: value })
      setChanged(current => new Map(current).set(item.id, value))
      message.success(value ? `Added “${item.term}” to your practice words` : `Stopped practising “${item.term}”`)
      await practice.reload()
      // The reloaded list is the truth again, including changes made on other pages.
      setChanged(current => {
        const next = new Map(current)
        next.delete(item.id)
        return next
      })
    } catch (error) {
      message.error(error.message || 'This word could not be changed. Please try again.')
    } finally {
      setPending(current => {
        const next = new Set(current)
        next.delete(item.id)
        return next
      })
    }
  }

  const practisingCount = practice.loading || practice.error ? null : practice.total
  const tabList = [
    { key: 'suggested', label: `Suggested${suggested.length ? ` (${suggested.length})` : ''}` },
    { key: 'practising', label: `Practising${practisingCount ? ` (${practisingCount})` : ''}` },
  ]
  const manage = <Link to={tab === 'practising' ? `${paths.vocabulary}?status=active` : paths.vocabulary} style={{ fontSize: token.fontSizeSM }}>
    {tab === 'practising' && practice.total > practice.items.length ? `View all ${practice.total}` : 'Manage'}
  </Link>
  const row = item => <WordRow key={item.id} item={item} practising={isPractising(item)} busy={pending.has(item.id)} onToggle={toggle}
    withExample={tab === 'suggested'} />

  let body
  if (tab === 'suggested') {
    body = suggested.length
      ? <Flex vertical gap={token.marginXS}>
        {suggestions.scenario && <OneLine>For: {suggestions.scenario}</OneLine>}
        <WordList label="Words for your next reply">{suggested.map(row)}</WordList>
      </Flex>
      : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} styles={{ image: { height: token.controlHeightLG } }}
        description={<Caption>Start talking and Mira will suggest words for your next reply here.</Caption>} />
  } else if (practice.loading) {
    body = <Skeleton active title={false} paragraph={{ rows: 3 }} />
  } else if (practice.error) {
    body = <Alert type="warning" showIcon title={practice.error} />
  } else if (!practice.items.length) {
    body = <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} styles={{ image: { height: token.controlHeightLG } }}
      description={<Caption>Choose words to practise, here or on the Vocabulary page, and Mira will use them in your conversations.</Caption>}>
      <Link to={paths.vocabulary}><Button size="small" icon={<PlusOutlined />}>Add vocabulary</Button></Link>
    </Empty>
  } else {
    body = <WordList label="Vocabulary you are practising">{practice.items.map(row)}</WordList>
  }

  // The shared panel body has no top padding; the tab bar needs a little room below it.
  return <Card title="Key Vocabulary" extra={manage} styles={{ ...styles, body: { ...styles?.body, paddingTop: token.paddingSM } }} tabList={tabList} activeTabKey={tab} onTabChange={setChosenTab}
    tabProps={{ size: 'small' }}>
    <Flex vertical gap={token.marginSM}>
      {onRegenerate && <Flex justify="flex-end">
        <Tooltip title={canRegenerate ? 'Find different words for this conversation' : 'Start the conversation to find words'}>
          <Button size="small" icon={<ReloadOutlined />} loading={regenerating} disabled={!canRegenerate}
            aria-label="Regenerate key vocabulary" onClick={() => { setChosenTab('suggested'); void onRegenerate() }}>Regenerate</Button>
        </Tooltip>
      </Flex>}
      {notice && <Alert type={notice.type} showIcon title={notice.message} />}
      {body}
    </Flex>
  </Card>
}
