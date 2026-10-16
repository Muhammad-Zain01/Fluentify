import { DeleteOutlined, EditOutlined } from '@ant-design/icons'
import { Button, Col, Empty, Flex, Row, Tag, Tooltip, Typography, theme } from 'antd'
import { formatMemoryDate, groupMemories, isPast, STATUS_LABELS } from '../../features/memory/presentation'
import Caption from '../Caption'
import { SettingsGroup } from '../settings/SettingsGroup'

function MemoryRow({ item, busy, onEdit, onDelete }) {
  const { token } = theme.useToken()
  const past = isPast(item)
  const status = item.status !== 'active' ? STATUS_LABELS[item.status] : past ? STATUS_LABELS.past : null
  return <Flex align="flex-start" justify="space-between" gap="middle" className="memory-row"
    style={{ padding: `${token.paddingSM}px ${token.padding}px`, opacity: status ? 0.7 : 1 }}>
    <Flex vertical gap={token.marginXXS} className="memory-row-copy">
      <Flex align="center" gap={token.marginXS} wrap>
        <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{item.label}</Typography.Text>
        {item.event_date && <Tag style={{ marginInlineEnd: 0 }}>{formatMemoryDate(item.event_date)}</Tag>}
        {status && <Tag color={item.status === 'completed' ? 'success' : 'default'} style={{ marginInlineEnd: 0 }}>{status}</Tag>}
        {item.manually_edited && <Tag style={{ marginInlineEnd: 0 }}>Edited</Tag>}
      </Flex>
      <Typography.Text>{item.value}</Typography.Text>
      <Caption>
        {item.evidence && !item.manually_edited ? <>You said “{item.evidence}” · </> : null}
        Last mentioned {formatMemoryDate(item.last_confirmed_at)}
      </Caption>
    </Flex>
    <Flex gap={token.marginXXS} className="memory-row-actions">
      <Tooltip title="Edit"><Button type="text" size="small" icon={<EditOutlined />} aria-label={`Edit ${item.label}`} disabled={busy} onClick={() => onEdit(item)} /></Tooltip>
      <Tooltip title="Forget"><Button type="text" size="small" danger icon={<DeleteOutlined />} aria-label={`Forget ${item.label}`} loading={busy} onClick={() => onDelete(item)} /></Tooltip>
    </Flex>
  </Flex>
}

export default function PersonalMemoryList({ items, pending, onEdit, onDelete, filtered = false }) {
  const { token } = theme.useToken()
  const sections = groupMemories(items).filter(section => section.items.length)
  if (!sections.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={<Caption>{filtered
      ? 'No memories match. Try another type or search.'
      : 'Nothing yet. Talk about your work, interests, goals and plans in a session, and Mira will remember them here.'}</Caption>} />
  }
  return <Row gutter={[token.margin, token.marginLG]}>
    {sections.map(section => <Col xs={24} xl={12} key={section.kind}>
      <SettingsGroup id={`memory-${section.kind}`} title={`${section.title} · ${section.items.length}`}>
        {section.items.map(item => <MemoryRow key={item.id} item={item} busy={pending.has(item.id)} onEdit={onEdit} onDelete={onDelete} />)}
      </SettingsGroup>
    </Col>)}
  </Row>
}
