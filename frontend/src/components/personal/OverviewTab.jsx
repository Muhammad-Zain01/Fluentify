import { CheckOutlined } from '@ant-design/icons'
import { Button, Card, Col, Empty, Flex, Row, Tag, Typography, theme } from 'antd'
import { categoryInfo, formatMemoryDate, isPast, timesLabel } from '../../features/memory/presentation'
import { semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'
import PanelHeading from '../overview/PanelHeading'
import MistakeExample from '../MistakeExample'

const TOP_MISTAKES = 3

function TopMistakes({ groups, onShowAll }) {
  const { token } = theme.useToken()
  const top = [...groups].sort((a, b) => b.occurrence_count - a.occurrence_count).slice(0, TOP_MISTAKES)
  return <Card style={{ height: '100%' }}>
    <PanelHeading title="Mistakes to practise next" description="Your most frequent mistake groups."
      action={groups.length > 0 && <Button type="link" size="small" onClick={onShowAll}>See all</Button>} />
    {!top.length
      ? <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={<Caption>No mistakes counted yet.</Caption>} />
      : <Flex vertical gap={token.marginSM} role="list">
        {top.map(group => {
          const category = categoryInfo(group.category)
          const example = group.recent_examples[0]
          return <Flex key={group.id} vertical gap={token.marginXXS} role="listitem">
            <Flex justify="space-between" align="center" gap="small">
              <Flex align="center" gap={token.marginXS} wrap style={{ minWidth: 0 }}>
                <Typography.Text strong>{group.label}</Typography.Text>
                <Tag bordered={false} style={{ ...semanticTone(token, category.tone), marginInlineEnd: 0 }}>{category.label}</Tag>
              </Flex>
              <Typography.Text style={{ flexShrink: 0, fontVariantNumeric: 'tabular-nums' }}>{timesLabel(group.occurrence_count)}</Typography.Text>
            </Flex>
            {example && <Caption className="memory-row-copy">“{example.said}” → “{example.better}”</Caption>}
          </Flex>
        })}
      </Flex>}
  </Card>
}

function GoalsAndPlans({ memories }) {
  const { token } = theme.useToken()
  const goals = memories.filter(item => item.kind === 'goal' && item.status === 'active')
  const events = memories.filter(item => item.kind === 'event' && !isPast(item))
    .sort((a, b) => (a.event_date || '9999').localeCompare(b.event_date || '9999'))
  const rows = [...goals.map(item => ({ item, tag: 'Goal' })), ...events.map(item => ({ item, tag: formatMemoryDate(item.event_date) || 'Upcoming' }))]
  return <Card style={{ height: '100%' }}>
    <PanelHeading title="Goals and plans" description="What you’re working towards, from your conversations." />
    {!rows.length
      ? <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={<Caption>Tell Mira what you want to achieve and it will appear here.</Caption>} />
      : <Flex vertical gap={token.marginSM} role="list">
        {rows.map(({ item, tag }) => <Flex key={item.id} align="flex-start" justify="space-between" gap="small" role="listitem">
          <Flex vertical className="memory-row-copy">
            <Typography.Text strong>{item.label}</Typography.Text>
            <Caption>{item.value}</Caption>
          </Flex>
          <Tag style={{ marginInlineEnd: 0, flexShrink: 0 }}>{tag}</Tag>
        </Flex>)}
      </Flex>}
  </Card>
}

function WeeklyReport({ report, placeholder }) {
  const { token } = theme.useToken()
  if (!report?.summary) {
    return <Card><PanelHeading title="This week" description="Your weekly report from your conversations." />{placeholder}</Card>
  }
  return <Card>
    <PanelHeading title="This week" description={report.level_note || 'Your weekly report from your conversations.'} />
    <Flex vertical gap={token.margin}>
      <Typography.Paragraph style={{ margin: 0 }}>{report.summary}</Typography.Paragraph>
      <Row gutter={[token.marginLG, token.margin]}>
        <Col xs={24} lg={8}>
          <Flex vertical gap={token.marginSM}>
            <Typography.Text strong>What went well</Typography.Text>
            {report.strengths.length ? report.strengths.map(item => <Flex vertical key={item.title} gap={token.marginXXS}>
              <Typography.Text>{item.title}</Typography.Text>
              {item.example && <Caption className="memory-row-copy">“{item.example}”</Caption>}
            </Flex>) : <Caption>Nothing stood out this week.</Caption>}
          </Flex>
        </Col>
        <Col xs={24} lg={8}>
          <Flex vertical gap={token.marginSM}>
            <Typography.Text strong>Focus on</Typography.Text>
            {report.focus_areas.length ? report.focus_areas.map(item => <Flex vertical key={item.title} gap={token.marginXXS}>
              <Typography.Text>{item.title}</Typography.Text>
              {item.example && <MistakeExample said={item.example} better={item.better} />}
            </Flex>) : <Caption>No clear focus area this week.</Caption>}
          </Flex>
        </Col>
        <Col xs={24} lg={8}>
          <Flex vertical gap={token.marginSM}>
            <Typography.Text strong>Next steps</Typography.Text>
            {report.next_steps.length
              ? <Flex vertical gap={token.marginXS} role="list">{report.next_steps.map(step => <Flex key={step} gap={token.marginXS} role="listitem">
                <CheckOutlined style={{ color: token.colorPrimary, marginTop: 4, flexShrink: 0 }} aria-hidden="true" />
                <Typography.Text>{step}</Typography.Text>
              </Flex>)}</Flex>
              : <Caption>Keep practising as usual.</Caption>}
          </Flex>
        </Col>
      </Row>
    </Flex>
  </Card>
}

export default function OverviewTab({ report, reportPlaceholder, memories, groups, onShowMistakes }) {
  const { token } = theme.useToken()
  return <Row gutter={[token.margin, token.margin]}>
    <Col span={24}><WeeklyReport report={report} placeholder={reportPlaceholder} /></Col>
    <Col xs={24} xl={12}><TopMistakes groups={groups} onShowAll={onShowMistakes} /></Col>
    <Col xs={24} xl={12}><GoalsAndPlans memories={memories} /></Col>
  </Row>
}
