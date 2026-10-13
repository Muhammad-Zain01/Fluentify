import { DeleteOutlined, EditOutlined, EllipsisOutlined, PauseCircleOutlined, PlayCircleOutlined } from '@ant-design/icons'
import { Button, Dropdown, Flex, Grid, Switch, Tag, Tooltip, Typography, theme } from 'antd'
import DataTable from '../data/DataTable'
import PronounceButton from './PronounceButton'
import { highlightParts, PAGE_SIZE, typeTag } from '../../features/vocabulary/presentation'

function Example({ text, term }) {
  const { token } = theme.useToken()
  if (!text) return <Typography.Text type="secondary">—</Typography.Text>
  return <Typography.Text className="vocabulary-example">
    {highlightParts(text, term).map((part, index) => part.match
      ? <Typography.Text key={index} strong style={{ color: token.colorPrimary }}>{part.text}</Typography.Text>
      : <span key={index}>{part.text}</span>)}
  </Typography.Text>
}

export default function VocabularyTable({
  page, filters, toolbar, pending, filtered, selection, onSort, onPage, onEdit, onToggle, onArchive, onAdd,
}) {
  const { token } = theme.useToken()
  // Pinned columns only leave enough room to scroll from tablet width up.
  const pin = Grid.useBreakpoint().md ? true : undefined
  // Pill-shaped tags, as in the vocabulary reference.
  const pill = { borderRadius: token.controlHeight, paddingInline: token.paddingSM }
  const columns = [
    {
      title: 'Word / Phrase', key: 'term', sortKey: 'term', width: 200, fixed: pin && 'left',
      render: (_, item) => <Flex align="center" justify="space-between" gap={token.marginXS} className="vocabulary-term">
        <Typography.Text strong>{item.term}</Typography.Text>
        <PronounceButton term={item.term} />
      </Flex>,
    },
    {
      title: 'Meaning', key: 'definition', width: 230,
      render: (_, item) => <Typography.Text className="vocabulary-meaning">{item.definition}</Typography.Text>,
    },
    {
      title: 'Part of Speech', key: 'type', width: 128,
      render: (_, item) => {
        const tag = typeTag(item)
        return <Tag color={tag.color} style={pill}>{tag.label}</Tag>
      },
    },
    {
      title: 'Example', key: 'example',
      render: (_, item) => <Example text={item.example_sentence} term={item.term} />,
    },
    {
      title: 'Level', key: 'cefr_level', sortKey: 'cefr_level', width: 84,
      render: (_, item) => item.cefr_level
        ? <Tag color="processing" style={pill} aria-label={`Level ${item.cefr_level}`}>{item.cefr_level}</Tag>
        : <Typography.Text type="secondary">—</Typography.Text>,
    },
    {
      title: 'Practice', key: 'active', width: 80, align: 'center',
      render: (_, item) => <Tooltip title={item.is_active ? 'Shown in your sessions' : 'Not practicing'}>
        <Switch size="small" checked={item.is_active} loading={pending.has(item.id)}
          onChange={checked => onToggle(item, checked)} aria-label={`Practice ${item.term} in sessions`} />
      </Tooltip>,
    },
    {
      title: '', key: 'actions', width: 56, align: 'center', fixed: pin && 'right',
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
        <Button type="text" size="small" icon={<EllipsisOutlined />} aria-label={`Actions for ${item.term}`} />
      </Dropdown>,
    },
  ]

  return <DataTable
    countNoun={['word', 'words']} toolbar={toolbar}
    columns={columns} dataSource={page.items} scrollX={1060}
    pagination={{ page: page.page, pageSize: page.page_size || PAGE_SIZE, total: page.total, onChange: onPage }}
    sort={{ field: filters.sort, order: filters.order }} onSortChange={onSort}
    selection={selection} onRowClick={onEdit} rowName={item => item.term} rowLabel={item => `Edit ${item.term}`}
    empty={{
      description: filtered ? 'Nothing matches your filters' : 'No vocabulary yet',
      action: !filtered && <Button type="primary" onClick={onAdd}>Add your first word</Button>,
    }}
  />
}
