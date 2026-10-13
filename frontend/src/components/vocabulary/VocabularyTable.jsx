import { DeleteOutlined } from '@ant-design/icons'
import { Button, Empty, Flex, Popconfirm, Switch, Table, Tag, Tooltip, Typography, theme } from 'antd'
import { categoryLabel, typeLabel } from '../../features/vocabulary/presentation'

const stop = event => event.stopPropagation()

function Synonyms({ synonyms }) {
  const { token } = theme.useToken()
  if (!synonyms?.length) return null
  return <Flex wrap gap={token.marginXXS} align="center" onClick={stop} aria-label="Similar words">
    <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Similar:</Typography.Text>
    {synonyms.map(synonym => <Tooltip key={synonym.term} title={synonym.note}>
      <Tag variant="filled" style={{ marginInlineEnd: 0 }} tabIndex={synonym.note ? 0 : undefined}
        aria-label={synonym.note ? `${synonym.term}: ${synonym.note}` : synonym.term}>{synonym.term}</Tag>
    </Tooltip>)}
  </Flex>
}

export default function VocabularyTable({ items, pending, filtered, pagination, onEdit, onToggle, onArchive, onAdd }) {
  const { token } = theme.useToken()
  const columns = [
    {
      title: 'Word or phrase', key: 'term', width: 240,
      render: (_, item) => <Flex vertical className="vocabulary-term">
        <Flex gap={token.marginXS} align="center" wrap>
          <Typography.Text strong>{item.term}</Typography.Text>
          {item.cefr_level && <Tag color="blue" variant="outlined" style={{ marginInlineEnd: 0 }} aria-label={`Level ${item.cefr_level}`}>{item.cefr_level}</Tag>}
        </Flex>
        <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
          {[typeLabel(item.item_type), item.part_of_speech, item.category && categoryLabel(item.category)].filter(Boolean).join(' · ')}
        </Typography.Text>
      </Flex>,
    },
    {
      title: 'Definition', key: 'definition',
      render: (_, item) => <Flex vertical gap={token.marginXXS} className="vocabulary-meaning">
        <Typography.Text>{item.definition}</Typography.Text>
        {item.example_sentence && <Typography.Text type="secondary" italic style={{ fontSize: token.fontSizeSM }}>{item.example_sentence}</Typography.Text>}
        <Synonyms synonyms={item.synonyms} />
      </Flex>,
    },
    {
      title: 'Practice', key: 'active', width: 100, align: 'center',
      render: (_, item) => <Tooltip title={item.is_active ? 'Shown in your sessions' : 'Not practicing'}>
        <Switch size="small" checked={item.is_active} loading={pending.has(item.id)} onClick={(_, event) => stop(event)}
          onChange={checked => onToggle(item, checked)} aria-label={`Practice ${item.term} in sessions`} />
      </Tooltip>,
    },
    {
      title: '', key: 'archive', width: 56, align: 'right',
      render: (_, item) => <Popconfirm title={`Archive “${item.term}”?`} description="It will be removed from your list and sessions." okText="Archive" okButtonProps={{ danger: true }}
        onConfirm={() => onArchive(item)} onPopupClick={stop}>
        <Button type="text" size="small" icon={<DeleteOutlined />} aria-label={`Archive ${item.term}`} onClick={stop} className="vocabulary-archive" />
      </Popconfirm>,
    },
  ]
  return <Table
    rowKey="id" columns={columns} dataSource={items} className="vocabulary-table" size="middle"
    scroll={{ x: 720 }}
    rowClassName="vocabulary-row-editable"
    onRow={item => ({
      onClick: () => onEdit(item), tabIndex: 0, role: 'button', 'aria-label': `Edit ${item.term}`,
      onKeyDown: event => { if (event.key === 'Enter' && event.target === event.currentTarget) onEdit(item) },
    })}
    pagination={{ ...pagination, showSizeChanger: false, hideOnSinglePage: true }}
    locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={filtered ? 'Nothing matches your filters' : 'No vocabulary yet'}>
      {!filtered && <Button type="primary" onClick={onAdd}>Add your first word</Button>}
    </Empty> }}
  />
}
