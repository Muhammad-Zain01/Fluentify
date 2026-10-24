import { AimOutlined, TrophyOutlined } from '@ant-design/icons'
import { Alert, Card, Col, Collapse, Flex, Grid, Progress, Row, Table, Tag, Typography, theme } from 'antd'
import { Link } from 'react-router'
import { paths } from '../../app/paths'
import { STUDY_ROLES, studyPlanRows } from '../../features/progress/presentation'
import Caption from '../Caption'
import MistakeExample from '../MistakeExample'
import PanelHeading from '../overview/PanelHeading'

function Section({ icon, title, children }) {
  const { token } = theme.useToken()
  return <Flex vertical gap={token.marginSM}>
    <Typography.Text strong>{icon} {title}</Typography.Text>
    {children}
  </Flex>
}

/** One row per skill: its level, its role this week, its share of practice time and what to do. */
function SkillPlanTable({ rows }) {
  const { token } = theme.useToken()
  const wide = Grid.useBreakpoint().md !== false
  const columns = [
    { title: 'Skill', dataIndex: 'label', width: wide ? 160 : undefined, render: (label, row) => <Flex vertical gap={token.marginXXS}>
      <Flex align="center" gap={token.marginXS} wrap>
        <Typography.Text strong style={{ whiteSpace: 'nowrap' }}>{label}</Typography.Text>
        {row.level && <Caption>{row.level.code}</Caption>}
      </Flex>
      {!wide && <Caption>{row.action}</Caption>}
    </Flex> },
    { title: 'This week', dataIndex: 'role', render: role => <Tag color={STUDY_ROLES[role].color} variant="filled">{STUDY_ROLES[role].label}</Tag> },
    { title: 'Practice time', dataIndex: 'time_share', width: wide ? 180 : 110, render: share => <Flex align="center" gap={token.marginXS}>
      <Progress percent={share} showInfo={false} size="small" style={{ margin: 0, flex: 1, minWidth: 40 }} aria-hidden="true" />
      <Typography.Text style={{ fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' }}>{share}%</Typography.Text>
    </Flex> },
    ...(wide ? [{ title: 'What to do', dataIndex: 'action' }] : []),
  ]
  return <Table rowKey="skill" size="small" pagination={false} columns={columns} dataSource={rows}
    aria-label="Study plan by skill" />
}

function FocusAreas({ areas, labels }) {
  const { token } = theme.useToken()
  if (!areas.length) return <Caption>There isn't enough verified evidence to choose a focus area yet.</Caption>
  return <Flex vertical gap={token.marginLG} role="list" aria-label="Fix first">
    {areas.map((area, index) => <Flex vertical gap={token.marginXS} key={area.title} role="listitem">
      <Flex align="center" gap={token.marginXS} wrap>
        <Typography.Text strong>{index + 1}. {area.title}</Typography.Text>
        <Tag variant="filled">{labels[area.skill]}</Tag>
      </Flex>
      <Typography.Text type="secondary">{area.why}</Typography.Text>
      <Flex vertical gap={token.marginXXS} role="list" aria-label={`How to practise: ${area.title}`}>
        {area.practice.map(step => <Flex gap={token.marginXS} key={step} role="listitem">
          <Typography.Text type="secondary" aria-hidden="true">•</Typography.Text>
          <Typography.Text>{step}</Typography.Text>
        </Flex>)}
      </Flex>
    </Flex>)}
  </Flex>
}

function Strengths({ strengths }) {
  const { token } = theme.useToken()
  if (!strengths.length) return <Caption>Not enough evidence for a clear strength yet.</Caption>
  return <Flex vertical gap={token.margin} role="list" aria-label="What's working">
    {strengths.map(item => <Flex vertical gap={token.marginXXS} key={item.skill} role="listitem">
      <Typography.Text strong>{item.title}</Typography.Text>
      <Typography.Text type="secondary">{item.detail}</Typography.Text>
    </Flex>)}
  </Flex>
}

function evidenceLine(evidence) {
  const examples = `${evidence.detected_examples} ${evidence.detected_examples === 1 ? 'example' : 'examples'}`
  const sessions = `${evidence.session_count} ${evidence.session_count === 1 ? 'conversation' : 'conversations'}`
  return `${evidence.label} · ${examples} in ${sessions}${evidence.seen_previously ? ' · also in your last report' : ''}`
}

/** The evidence behind the plan: quoted examples with corrections, strength quotes and skill notes. */
function DetailedReport({ report, labels, details }) {
  const { token } = theme.useToken()
  return <Flex vertical gap={token.marginLG}>
    {report.focus_areas.map(area => <Section key={area.title} title={`Behind “${area.title}”`}>
      {area.evidence.map(evidence => <Flex vertical gap={token.marginSM} key={evidence.key}>
        <Caption>{evidenceLine(evidence)}</Caption>
        {evidence.examples.map((example, index) => <MistakeExample key={`${example.session_id}-${index}`} said={example.quote} better={example.better} why={example.note}>
          <Link to={paths.practice(example.session_id)} style={{ paddingInlineStart: token.fontSize + token.marginXS }}>Open conversation</Link>
        </MistakeExample>)}
      </Flex>)}
    </Section>)}
    {report.strengths.length > 0 && <Section title="What went well, in your words">
      {report.strengths.map(item => item.quotes.map((quote, index) => <Flex vertical gap={token.marginXXS} key={`${item.skill}-${index}`}>
        <Typography.Text>“{quote.quote}”</Typography.Text>
        <Caption>{labels[item.skill]} · {quote.note}</Caption>
      </Flex>))}
    </Section>}
    <Section title="Skill by skill">
      {report.skills.map(skill => skill.note && <Flex vertical gap={token.marginXXS} key={skill.key}>
        <Typography.Text strong>{skill.label}{skill.level ? ` · ${skill.level.code}` : ''}</Typography.Text>
        <Typography.Text type="secondary">{skill.note}</Typography.Text>
      </Flex>)}
    </Section>
    {report.focus_areas.length > 0 && <Caption>Example counts are distinct quoted findings, not totals of every error.</Caption>}
    {details}
  </Flex>
}

/** The weekly study plan: assessment, time per skill, strengths, what to fix first, then the evidence. */
export default function StudyPlanCard({ report, placeholder, details }) {
  const { token } = theme.useToken()
  if (!report?.summary) return <Card><PanelHeading title="Your study plan" />{placeholder}</Card>
  const rows = studyPlanRows(report)
  const labels = Object.fromEntries(report.skills.map(skill => [skill.key, skill.label]))
  return <Card>
    <Flex vertical gap={token.marginLG}>
      <Flex vertical gap={token.marginXS}>
        <PanelHeading title="Your study plan" description="Spend more time on focus skills and less on strengths." />
        <Typography.Paragraph style={{ margin: 0 }}>{report.summary}</Typography.Paragraph>
      </Flex>
      {rows.length ? <SkillPlanTable rows={rows} />
        : <Alert type="info" showIcon title="Refresh the report to get your study plan." />}
      <Row gutter={[token.marginXL, token.marginLG]}>
        <Col xs={24} lg={15}><Section icon={<AimOutlined />} title="Fix first"><FocusAreas areas={report.focus_areas} labels={labels} /></Section></Col>
        <Col xs={24} lg={9}><Section icon={<TrophyOutlined />} title="What's working"><Strengths strengths={report.strengths} /></Section></Col>
      </Row>
      <Collapse items={[{ key: 'details', label: 'Detailed report', children: <DetailedReport report={report} labels={labels} details={details} /> }]} />
    </Flex>
  </Card>
}
