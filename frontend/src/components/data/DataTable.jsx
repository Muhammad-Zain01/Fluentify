import { CloseOutlined } from '@ant-design/icons'
import { Button, Card, Empty, Flex, Table, Tag, Typography, theme } from 'antd'

// Clicks on controls inside a row (switches, buttons, menus, checkboxes) never open the row.
const INTERACTIVE = 'button, a, input, label, [role="switch"], [role="menuitem"], .ant-table-selection-column, .ant-dropdown, [data-row-click="ignore"]'

const ORDER_FROM_ANTD = { ascend: 'asc', descend: 'desc' }
const ORDER_TO_ANTD = { asc: 'ascend', desc: 'descend' }

function rangeText(total, [from, to]) {
  return total ? `${from}–${to} of ${total}` : ''
}

/**
 * The shared table surface for overview pages: a zero-padding Card with a
 * heading, count, toolbar, optional bulk-action bar, the Ant Design table and
 * pagination with a range summary.
 *
 * Paging and sorting are either done by the server (`pagination.total` and
 * `sort` set; columns mark `sortKey`) or by Ant Design on the given rows
 * (`pagination.pageSize` only; columns pass their own `sorter`).
 */
export default function DataTable({
  title, count, countNoun = ['item', 'items'], toolbar, columns, dataSource, rowKey = 'id', loading = false,
  pagination, sort, onSortChange, selection, onRowClick, rowLabel, rowRole = 'button', isRowClickable = () => true,
  empty, scrollX = 800, className = '',
}) {
  const { token } = theme.useToken()
  const total = count ?? pagination?.total ?? dataSource.length
  const selected = selection?.selectedKeys || []
  const serverPaging = pagination?.total != null

  const tableColumns = columns.map(({ sortKey, ...column }) => sortKey ? {
    ...column,
    key: column.key || sortKey,
    sorter: true,
    sortOrder: sort?.field === sortKey ? ORDER_TO_ANTD[sort.order] : null,
    sortDirections: ['ascend', 'descend', 'ascend'],
    showSorterTooltip: false,
    __sortKey: sortKey,
  } : column)

  function handleChange(_, __, sorter, { action }) {
    if (action !== 'sort' || !onSortChange) return
    const column = Array.isArray(sorter) ? sorter[0]?.column : sorter.column
    const field = column?.__sortKey
    if (field) onSortChange(field, ORDER_FROM_ANTD[sorter.order] || 'asc')
  }

  return <Card className={`data-table-card ${className}`.trim()} styles={{ body: { padding: 0 } }}>
    <Flex vertical gap="small" style={{ padding: token.padding }}>
      <Flex justify="space-between" align="center" gap="small">
        <Typography.Title level={4} className="page-title" style={{ fontSize: token.fontSizeLG }}>{title}</Typography.Title>
        <Tag variant="filled" style={{ marginInlineEnd: 0, fontVariantNumeric: 'tabular-nums' }}>
          {total} {total === 1 ? countNoun[0] : countNoun[1]}
        </Tag>
      </Flex>
      {toolbar && <Flex wrap gap="small" align="center" className="data-table-toolbar">{toolbar}</Flex>}
      {selected.length > 0 && <Flex wrap gap="small" align="center" justify="space-between" role="region" aria-label="Bulk actions"
        style={{ padding: `${token.paddingXS}px ${token.paddingSM}px`, background: token.colorPrimaryBg, borderRadius: token.borderRadius }}>
        <Typography.Text strong style={{ fontVariantNumeric: 'tabular-nums' }}>{selected.length} selected</Typography.Text>
        <Flex wrap gap="small" align="center">
          {selection.actions}
          <Button type="text" size="small" icon={<CloseOutlined />} onClick={() => selection.onChange([])}>Clear selection</Button>
        </Flex>
      </Flex>}
    </Flex>
    <Table
      rowKey={rowKey} columns={tableColumns} dataSource={dataSource} loading={loading}
      className="data-table" size="middle" scroll={{ x: scrollX }} onChange={handleChange}
      rowSelection={selection ? {
        selectedRowKeys: selected, onChange: keys => selection.onChange(keys), preserveSelectedRowKeys: true,
        columnWidth: 48, getCheckboxProps: row => ({ 'aria-label': `Select ${rowLabel ? rowLabel(row) : 'row'}` }),
      } : undefined}
      rowClassName={row => onRowClick && isRowClickable(row) ? 'data-table-row-clickable' : ''}
      onRow={row => {
        if (!onRowClick || !isRowClickable(row)) return {}
        return {
          tabIndex: 0, role: rowRole, 'aria-label': rowLabel?.(row),
          onClick: event => { if (!event.target.closest(INTERACTIVE)) onRowClick(row) },
          onKeyDown: event => { if (event.key === 'Enter' && event.target === event.currentTarget) onRowClick(row) },
        }
      }}
      pagination={pagination === false ? false : {
        ...(serverPaging
          ? { current: pagination.page, pageSize: pagination.pageSize, total: pagination.total, onChange: pagination.onChange }
          : { pageSize: pagination?.pageSize || 10 }),
        showSizeChanger: false, hideOnSinglePage: !serverPaging, showTotal: rangeText, size: 'default',
      }}
      locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={empty?.description || 'Nothing here yet'}>{empty?.action}</Empty> }}
    />
  </Card>
}
