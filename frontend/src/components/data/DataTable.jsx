import { CloseOutlined } from '@ant-design/icons'
import { Button, Card, Empty, Flex, Table, Typography, theme } from 'antd'

// Clicks on controls inside a row (switches, buttons, menus, checkboxes) never open the row.
const INTERACTIVE = 'button, a, input, label, [role="switch"], [role="menuitem"], .ant-table-selection-column, .ant-dropdown, [data-row-click="ignore"]'

const ORDER_FROM_ANTD = { ascend: 'asc', descend: 'desc' }
const ORDER_TO_ANTD = { asc: 'ascend', desc: 'descend' }

/**
 * The shared table for overview pages: a toolbar row on the page canvas
 * (search, filter chips, sort) above a white card that holds only the table,
 * an optional bulk-action bar and the pagination with a range summary.
 *
 * Paging and sorting are either done by the server (`pagination.total` and
 * `sort` set; columns mark `sortKey`) or by Ant Design on the given rows
 * (`pagination.pageSize` only; columns pass their own `sorter`).
 */
export default function DataTable({
  countNoun = ['item', 'items'], toolbar, columns, dataSource, rowKey = 'id', loading = false,
  pagination, sort, onSortChange, selection, onRowClick, rowName, rowLabel = rowName, rowRole = 'button',
  isRowClickable = () => true, empty, scrollX = 800, className = '',
}) {
  const { token } = theme.useToken()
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

  const rangeText = (total, [from, to]) => total ? `${from}–${to} of ${total} ${total === 1 ? countNoun[0] : countNoun[1]}` : ''

  return <Flex vertical gap={token.marginSM} className={`data-table-section ${className}`.trim()}>
    {toolbar && <Flex wrap gap="small" align="center" className="data-table-toolbar">{toolbar}</Flex>}
    <Card className="data-table-card" styles={{ body: { padding: 0 } }}>
      {selected.length > 0 && <Flex wrap gap="small" align="center" justify="space-between" role="region" aria-label="Bulk actions"
        style={{ padding: `${token.paddingXS}px ${token.padding}px`, background: token.colorPrimaryBg, borderBottom: `${token.lineWidth}px solid ${token.colorBorderSecondary}` }}>
        <Typography.Text strong style={{ fontVariantNumeric: 'tabular-nums' }}>{selected.length} selected</Typography.Text>
        <Flex wrap gap="small" align="center">
          {selection.actions}
          <Button type="text" size="small" icon={<CloseOutlined />} onClick={() => selection.onChange([])}>Clear selection</Button>
        </Flex>
      </Flex>}
      <Table
        rowKey={rowKey} columns={tableColumns} dataSource={dataSource} loading={loading}
        className="data-table" size="middle" scroll={{ x: scrollX }} onChange={handleChange}
        rowSelection={selection ? {
          selectedRowKeys: selected, onChange: keys => selection.onChange(keys), preserveSelectedRowKeys: true,
          columnWidth: 48, getCheckboxProps: row => ({ 'aria-label': `Select ${rowName ? rowName(row) : 'row'}` }),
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
          showSizeChanger: false, hideOnSinglePage: !serverPaging, showTotal: rangeText,
        }}
        locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={empty?.description || 'Nothing here yet'}>{empty?.action}</Empty> }}
      />
    </Card>
  </Flex>
}
