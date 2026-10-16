import { CheckOutlined } from '@ant-design/icons'
import { Card, Col, Flex, Row, Typography, theme } from 'antd'
import Caption from '../Caption'
import PanelHeading from '../overview/PanelHeading'
import MistakeExample from '../MistakeExample'

export default function WeeklyReportCard({ report, placeholder }) {
  const { token } = theme.useToken()
  if (!report?.summary) {
    return <Card><PanelHeading title="Summary" description="Your weekly report from your conversations." />{placeholder}</Card>
  }
  return <Card>
    <PanelHeading title="Summary" description={report.level_note || 'Your weekly report from your conversations.'} />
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
