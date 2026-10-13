import { DeleteOutlined, EditOutlined, MoreOutlined, PauseCircleOutlined, PlayCircleOutlined } from '@ant-design/icons'
import { Button, Dropdown, Flex, Switch, Tag, Tooltip, Typography, theme } from 'antd'
import DataTable from '../data/DataTable'
import PronounceButton from './PronounceButton'
import { categoryLabel, highlightParts, PAGE_SIZE, typeTag } from '../../features/vocabulary/presentation'
import Caption from '../Caption'

const numeric = { fontVariantNumeric: 'tabular-nums' }

function formatAdded(value) {
  return new Date(value).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

function Example({ text, term }) {
  const { token } = theme.useToken()
  if (!text) return <Typography.Text type="secondary">—</Typography.Text>
  return <Typography.Text type="secondary" className="vocabulary-example">
    {highlightParts(text, term).map((part, index) => part.match
      ? <Typography.Text key={index} strong style={{ color: token.colorPrimary }}>{part.text}</Typography.Text>
      : <span key={index}>{part.text}</span>)}
  </Typography.Text>
}

function Synonyms({ synonyms }) {
  const { token } = theme.useToken()
  if (!synonyms?.length) return null
  return <Flex wrap gap={token.marginXXS} align="center" aria-label="Similar words" data-row-click="ignore">
    {synonyms.map(synonym => <Tooltip key={synonym.term} title={synonym.note}>
      <Tag tabIndex={synonym.note ? 0 : undefined} aria-label={synonym.note ? `${synonym.term}: ${synonym.note}` : synonym.term}>
        {synonym.term}
      </Tag>
    </Tooltip>)}
  </Flex>
}

export default function VocabularyTable({
  page, filters, toolbar, pending, filtered, selection, onSort, onPage, onEdit, onToggle, onArchive, onAdd,
}) {
  const { token } = theme.useToken()
  const columns = [
    {
      title: 'Word or phrase', key: 'term', sortKey: 'term', width: 200, fixed: 'left',
      render: (_, item) => <Flex vertical gap={token.marginXXS} className="vocabulary-term">
        <Flex align="center" gap={token.marginXXS}>
          <Typography.Text strong>{item.term}</Typography.Text>
          <PronounceButton term={item.term} />
        </Flex>
        {item.category && <Caption>{categoryLabel(item.category)}</Caption>}
      </Flex>,
    },
    {
      title: 'Meaning', key: 'definition',
      render: (_, item) => <Flex vertical gap={token.marginXS} className="vocabulary-meaning">
        <Typography.Text>{item.definition}</Typography.Text>
        <Synonyms synonyms={item.synonyms} />
      </Flex>,
    },
    {
      title: 'Type', key: 'type', width: 120,
      render: (_, item) => {
        const tag = typeTag(item)
        return <Tag color={tag.color}>{tag.label}</Tag>
      },
    },
    {
      title: 'Example', key: 'example',
      render: (_, item) => <Example text={item.example_sentence} term={item.term} />,
    },
    {
      title: 'Level', key: 'cefr_level', sortKey: 'cefr_level', width: 88,
      render: (_, item) => item.cefr_level
        ? <Tag color="processing" aria-label={`Level ${item.cefr_level}`}>{item.cefr_level}</Tag>
        : <Typography.Text type="secondary">—</Typography.Text>,
    },
    {
      title: 'Practice', key: 'active', width: 88, align: 'center',
      render: (_, item) => <Tooltip title={item.is_active ? 'Shown in your sessions' : 'Not practicing'}>
        <Switch size="small" checked={item.is_active} loading={pending.has(item.id)}
          onChange={checked => onToggle(item, checked)} aria-label={`Practice ${item.term} in sessions`} />
      </Tooltip>,
    },
    {
      title: 'Added', key: 'created_at', sortKey: 'created_at', width: 124,
      render: (_, item) => <Typography.Text type="secondary" style={numeric}>{formatAdded(item.created_at)}</Typography.Text>,
    },
    {
      title: '', key: 'actions', width: 48, align: 'right', fixed: 'right',
      render: (_, item) => <Dropdown trigger={['click']} placement="bottomRight" menu={{
        items: [
          { key: 'edit', icon: <EditOutlined />, label: 'Edit' },
          item.is_active
            ? { key: 'stop', icon: <PauseCircleOutlined />, label: 'Stop practicing' }
            : { key: 'practice', icon: <PlayCircleOutlined />, label: 'Practice in sessions' },
          { type: 'divider' },
          { key: 'archive', icon: <DeleteOutlined />, label: 'Archive', danger: true },
        ],
        onClick: ({ key }) => {
          if (key === 'edit') onEdit(item)
          if (key === 'practice' || key === 'stop') onToggle(item, key === 'practice')
          if (key === 'archive') onArchive(item)
        },
      }}>
        <Button type="text" size="small" icon={<MoreOutlined />} aria-label={`Actions for ${item.term}`} />
      </Dropdown>,
    },
  ]

  return <DataTable
    title="Your vocabulary" countNoun={['item', 'items']} toolbar={toolbar}
    columns={columns} dataSource={page.items} scrollX={1120}
    pagination={{ page: page.page, pageSize: page.page_size || PAGE_SIZE, total: page.total, onChange: onPage }}
    sort={{ field: filters.sort, order: filters.order }} onSortChange={onSort}
    selection={selection} onRowClick={onEdit} rowName={item => item.term} rowLabel={item => `Edit ${item.term}`}
    empty={{
      description: filtered ? 'Nothing matches your filters' : 'No vocabulary yet',
      action: !filtered && <Button type="primary" onClick={onAdd}>Add your first word</Button>,
    }}
  />
}
