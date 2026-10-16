import { DeleteOutlined } from '@ant-design/icons'
import { Button, Card, Col, Divider, Empty, Flex, Row, Tag, Tooltip, Typography, theme } from 'antd'
import { Fragment } from 'react'
import { categoryInfo, formatMemoryDate, timesLabel } from '../../features/memory/presentation'
import { semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'
import MistakeExample from '../MistakeExample'

function MistakeGroup({ group, busy, onDelete }) {
  const { token } = theme.useToken()
  const category = categoryInfo(group.category)
  const tone = semanticTone(token, category.tone)
  return <Card size="small" role="listitem" style={{ height: '100%' }} aria-label={`${group.label}: ${timesLabel(group.occurrence_count).toLowerCase()}`}
    styles={{ body: { padding: token.padding } }}>
    <Flex vertical gap={token.marginSM}>
      <Flex align="flex-start" justify="space-between" gap="middle">
        <Flex vertical gap={token.marginXXS} style={{ minWidth: 0 }}>
          <Flex align="center" gap={token.marginXS} wrap>
            <Typography.Text strong>{group.label}</Typography.Text>
            <Tag variant="filled" style={{ ...tone, marginInlineEnd: 0 }}>{category.label}</Tag>
          </Flex>
          <Caption>Last seen {formatMemoryDate(group.last_seen_at)} · First seen {formatMemoryDate(group.first_seen_at)}</Caption>
        </Flex>
        <Flex align="center" gap={token.marginXS} style={{ flexShrink: 0 }}>
          <Typography.Text strong style={{ fontVariantNumeric: 'tabular-nums' }}>{timesLabel(group.occurrence_count)}</Typography.Text>
          <Tooltip title="Forget this group">
            <Button type="text" size="small" danger icon={<DeleteOutlined />} aria-label={`Forget ${group.label}`} loading={busy} onClick={() => onDelete(group)} />
          </Tooltip>
        </Flex>
      </Flex>
      {group.recent_examples.length > 0 && <Flex vertical gap={token.marginSM} role="list" aria-label={`Recent ${group.label} examples`}>
        {group.recent_examples.map((example, index) => <Fragment key={`${example.seen_at}-${index}`}>
          {index > 0 && <Divider style={{ margin: 0 }} />}
          <div role="listitem">
            <MistakeExample {...example}><Caption style={{ paddingInlineStart: token.fontSize + token.marginXS }}>{formatMemoryDate(example.seen_at)}</Caption></MistakeExample>
          </div>
        </Fragment>)}
      </Flex>}
    </Flex>
  </Card>
}

export default function MistakeGroupList({ groups, pending, onDelete, filtered }) {
  const { token } = theme.useToken()
  if (!groups.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={<Caption>{filtered
      ? 'No mistakes in this category yet.'
      : 'No mistakes remembered yet. When Mira corrects you in a session, the mistake is grouped and counted here.'}</Caption>} />
  }
  return <Row gutter={[token.margin, token.margin]} role="list" aria-label="Mistakes you keep making">
    {groups.map(group => <Col xs={24} xl={12} key={group.id} role="none">
      <MistakeGroup group={group} busy={pending.has(group.id)} onDelete={onDelete} />
    </Col>)}
  </Row>
}
