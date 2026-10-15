import { Button, Card, Col, Empty, Flex, Progress, Row, Tag, Typography, theme } from 'antd'
import { categoryInfo, formatMemoryDate, isPast, timesLabel } from '../../features/memory/presentation'
import { semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'
import { PanelHeading } from '../overview/PracticeCharts'
import PreviewTag from './PreviewTag'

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

function SkillBreakdown({ subskills }) {
  const { token } = theme.useToken()
  const tones = { grammar: 'success', vocabulary: 'purple', fluency: 'primary' }
  return <Card>
    <PanelHeading title="Skill breakdown" description="Finer skills inside grammar, vocabulary and fluency." action={<PreviewTag />} />
    <Row gutter={[token.marginLG, token.marginSM]} role="list">
      {subskills.map(item => <Col xs={24} md={12} xl={8} key={item.name} role="listitem">
        <Flex vertical gap={token.marginXXS}>
          <Flex justify="space-between" gap="small">
            <Typography.Text>{item.name}</Typography.Text>
            <Typography.Text strong style={{ fontVariantNumeric: 'tabular-nums' }}>{item.score}</Typography.Text>
          </Flex>
          <Progress percent={item.score} showInfo={false} size={{ height: 6 }} strokeColor={semanticTone(token, tones[item.skill]).color}
            railColor={token.colorFillSecondary} style={{ margin: 0 }} aria-label={`${item.name}: ${item.score} out of 100`} />
        </Flex>
      </Col>)}
    </Row>
  </Card>
}

export default function OverviewTab({ memories, groups, subskills, onShowMistakes }) {
  const { token } = theme.useToken()
  return <Row gutter={[token.margin, token.margin]}>
    <Col xs={24} xl={12}><TopMistakes groups={groups} onShowAll={onShowMistakes} /></Col>
    <Col xs={24} xl={12}><GoalsAndPlans memories={memories} /></Col>
    <Col span={24}><SkillBreakdown subskills={subskills} /></Col>
  </Row>
}
