import { Alert, Card, Collapse, Flex, Tag, Typography, theme } from 'antd'
import { Link } from 'react-router'
import { paths } from '../../app/paths'
import Caption from '../Caption'
import MistakeExample from '../MistakeExample'
import PanelHeading from '../overview/PanelHeading'

function EvidenceExamples({ evidence }) {
  const { token } = theme.useToken()
  return <Flex vertical gap={token.margin}>
    {evidence.examples.map((example, index) => <Flex vertical gap={token.marginXS} key={`${example.session_id}-${index}`}>
      <MistakeExample said={example.quote} better={example.better} />
      <Caption>{example.note}</Caption>
      <Link to={paths.practice(example.session_id)}>Open conversation</Link>
    </Flex>)}
  </Flex>
}

function PriorityDetails({ priority, index }) {
  const { token } = theme.useToken()
  const { evidence, target } = priority
  return <Flex vertical gap={token.margin}>
    <Flex align="center" justify="space-between" gap="small" wrap>
      <Typography.Text strong>{index === 0 ? 'Main priority' : 'Secondary priority'}: {priority.title}</Typography.Text>
      <Tag>{priority.minutes} min practice</Tag>
    </Flex>
    <Flex vertical gap={token.marginXXS}>
      <Typography.Text>{priority.rationale}</Typography.Text>
      <Caption>
        {evidence.label} · {evidence.detected_examples} distinct quoted {evidence.detected_examples === 1 ? 'example' : 'examples'}
        {' across '}{evidence.session_count} {evidence.session_count === 1 ? 'conversation' : 'conversations'}
        {evidence.seen_previously ? ' · Also detected in the previous report' : ''}
      </Caption>
    </Flex>
    <Flex vertical gap={token.marginXS}>
      <Typography.Text strong>Practise in your next session</Typography.Text>
      <Flex vertical gap={token.marginXS} role="list" aria-label={`Practice steps: ${priority.title}`}>
        {priority.practice_steps.map((step, stepIndex) => <Flex gap={token.marginXS} key={stepIndex} role="listitem">
          <Typography.Text type="secondary" style={{ flexShrink: 0, whiteSpace: 'nowrap' }}>{stepIndex + 1}.</Typography.Text>
          <Typography.Text>{step}</Typography.Text>
        </Flex>)}
      </Flex>
    </Flex>
    <Flex vertical gap={token.marginXXS}>
      <Typography.Text strong>Practice target: {target.successes} of {target.attempts} attempts</Typography.Text>
      <Typography.Text>{target.criterion}</Typography.Text>
      <Caption>A goal for your practice, not your measured accuracy.</Caption>
    </Flex>
    <Flex vertical gap={token.marginXXS}>
      <Typography.Text strong>Check in a different conversation</Typography.Text>
      <Typography.Text>{priority.next_check}</Typography.Text>
    </Flex>
    <Flex vertical gap={token.marginXS}>
      <Typography.Text strong>Examples and corrections</Typography.Text>
      <EvidenceExamples evidence={evidence} />
    </Flex>
  </Flex>
}

/** Retain original report content explicitly; do not manufacture a plan for it. */
function HistoricalReport({ report, details }) {
  const { token } = theme.useToken()
  return <Card>
    <Flex vertical gap={token.margin}>
      <PanelHeading title="Assessment" />
      <Typography.Paragraph style={{ margin: 0 }}>{report.summary}</Typography.Paragraph>
      <Alert type="info" showIcon title="Use Refresh report to generate priorities with evidence, practice tasks, and targets." />
      <Collapse items={[{ key: 'original', label: 'Detailed report', children: <Flex vertical gap={token.marginSM}>
        {report.level_note && <Caption>{report.level_note}</Caption>}
        <Typography.Text strong>What went well</Typography.Text>
        {report.strengths.map((item, index) => <Flex vertical key={index}>
          <Typography.Text>{item.title}</Typography.Text>
          {item.example && <Caption>“{item.example}”</Caption>}
        </Flex>)}
        <Typography.Text strong>Focus areas</Typography.Text>
        {report.focus_areas.map((item, index) => <Flex vertical gap={token.marginXXS} key={index}>
          <Typography.Text>{item.title}</Typography.Text>
          {item.example && <MistakeExample said={item.example} better={item.better} />}
        </Flex>)}
        <Typography.Text strong>Original next steps</Typography.Text>
        {report.next_steps.map((step, index) => <Typography.Text key={index}>{step}</Typography.Text>)}
        {details}
      </Flex> }]} />
    </Flex>
  </Card>
}

export default function WeeklyReportCard({ report, placeholder, details }) {
  const { token } = theme.useToken()
  if (!report?.summary) return <Card><PanelHeading title="Assessment" />{placeholder}</Card>
  if (report.format_version === 1) return <HistoricalReport report={report} details={details} />
  const primary = report.priorities[0]
  const skill = primary && (report.skills.find(item => item.key === primary.evidence.skill)?.label ?? primary.evidence.label)
  return <Card>
    <Flex vertical gap={token.margin}>
      <Flex vertical gap={token.marginXS}>
        <PanelHeading title="Assessment" />
        <Typography.Paragraph style={{ margin: 0 }}>{report.summary}</Typography.Paragraph>
      </Flex>
      {primary ? <Flex vertical gap={token.marginXXS}>
        <Typography.Text strong>Focus first: {skill}</Typography.Text>
        <Typography.Text>{primary.title}</Typography.Text>
        <Caption>{primary.rationale}</Caption>
      </Flex> : <Typography.Text type="secondary">There isn't enough verified evidence to choose a specific practice priority yet.</Typography.Text>}
      <Collapse items={[{ key: 'details', label: 'Detailed report', children: <Flex vertical gap={token.marginLG}>
        {report.priorities.map((priority, index) => <PriorityDetails key={priority.evidence.key} priority={priority} index={index} />)}
        {report.priorities.length > 0 && <Caption>Example counts describe selected, verified findings, not exhaustive error totals or accuracy rates.</Caption>}
        {details}
      </Flex> }]} />
    </Flex>
  </Card>
}
