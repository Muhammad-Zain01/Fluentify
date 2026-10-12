import { Button, Card, Col, Flex, Progress, Row, Statistic, Typography } from 'antd'
import { useNavigate } from 'react-router'
import { paths } from '../app/paths'

const weeklyPractice = [
  { label: 'Mon', percent: 65 },
  { label: 'Tue', percent: 42 },
  { label: 'Wed', percent: 78 },
  { label: 'Thu', percent: 30 },
  { label: 'Fri', percent: 55 },
]

const skills = [
  { label: 'Speaking', percent: 72 },
  { label: 'Vocabulary', percent: 58 },
  { label: 'Confidence', percent: 64 },
]

export default function DashboardPage() {
  const navigate = useNavigate()
  return <Flex vertical gap="large" className="page-content">
    <Flex vertical gap="small">
      <Typography.Title level={2} className="page-title">Dashboard</Typography.Title>
      <Typography.Text type="secondary">A quick view of your English practice. These overview numbers are demo data.</Typography.Text>
    </Flex>

    <Row gutter={[16, 16]}>
      <Col xs={24} sm={8}><Card><Statistic title="Practice sessions" value={12} /></Card></Col>
      <Col xs={24} sm={8}><Card><Statistic title="Minutes practiced" value={186} suffix="min" /></Card></Col>
      <Col xs={24} sm={8}><Card><Statistic title="Current streak" value={4} suffix="days" /></Card></Col>
    </Row>

    <Row gutter={[16, 16]}>
      <Col xs={24} lg={14}>
        <Card title="Weekly practice">
          <Flex vertical gap="middle">
            {weeklyPractice.map(day => <Flex key={day.label} align="center" gap="middle">
              <Typography.Text className="chart-label">{day.label}</Typography.Text>
              <Progress percent={day.percent} showInfo={false} />
            </Flex>)}
          </Flex>
        </Card>
      </Col>
      <Col xs={24} lg={10}>
        <Card title="Skill overview">
          <Flex vertical gap="middle">
            {skills.map(skill => <Flex key={skill.label} vertical gap="small">
              <Flex justify="space-between"><Typography.Text>{skill.label}</Typography.Text><Typography.Text type="secondary">{skill.percent}%</Typography.Text></Flex>
              <Progress percent={skill.percent} showInfo={false} />
            </Flex>)}
          </Flex>
        </Card>
      </Col>
    </Row>

    <Card title="Next step" extra={<Button type="link" onClick={() => navigate(paths.sessions)}>Open sessions</Button>}>
      <Typography.Text type="secondary">Start a short conversation with Mira to keep practicing.</Typography.Text>
    </Card>
  </Flex>
}
