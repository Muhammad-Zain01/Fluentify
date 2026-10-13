import { CommentOutlined, FireFilled, RightOutlined, SettingOutlined, TeamOutlined, ProjectOutlined } from '@ant-design/icons'
import { Avatar, Button, Card, Col, Flex, Modal, Row, Tag, Typography, theme } from 'antd'
import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router'
import { paths } from '../../app/paths'
import { dashboardPreview } from '../../features/sessions/dashboardPreview'
import { dashboardDimensions, semanticTone } from '../../theme/designSystem'
import { DistributionChart, PanelHeading } from './PracticeCharts'

const icons = { conversation: <CommentOutlined />, business: <ProjectOutlined />, travel: <TeamOutlined />, hobbies: <SettingOutlined /> }

function PreviewRow({ item, meta, score, onOpen, last }) {
  const { token } = theme.useToken()
  return <Flex gap="small" align="center" className="dashboard-list-row" style={{ minHeight: dashboardDimensions.listRow, paddingBlock: token.paddingXS, borderBottom: last ? undefined : `${token.lineWidth}px solid ${token.colorBorderSecondary}` }}>
    <Avatar shape={item.tone ? 'square' : 'circle'} size={dashboardDimensions.listAvatar} icon={icons[item.icon]} style={{ ...semanticTone(token, item.tone || (item.icon === 'conversation' ? 'primary' : 'neutral')), flexShrink: 0 }} />
    <Flex vertical gap={token.marginXXS} className="dashboard-row-copy">
      <Typography.Text strong style={{ fontSize: token.fontSizeSM }}>{item.title}</Typography.Text>
      <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{item.description || meta}</Typography.Text>
    </Flex>
    {score != null ? <Tag color={score >= 80 ? 'success' : 'processing'} style={{ marginInlineEnd: 0 }}>{score}%</Tag> : <Flex vertical align="flex-end" className="dashboard-row-schedule">
      <Typography.Text style={{ fontSize: token.fontSizeSM }}>{item.when}</Typography.Text>
      <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{item.time}</Typography.Text>
    </Flex>}
    <Button type="text" size="small" icon={<RightOutlined />} aria-label={`View ${item.title}`} onClick={onOpen} />
  </Flex>
}

export default function DashboardPanels({ now, creating, onStart }) {
  const { token } = theme.useToken()
  const [details, setDetails] = useState(null)
  const { hash } = useLocation()
  useEffect(() => {
    if (hash === '#upcoming-lessons' || hash === '#vocabulary-progress') {
      document.getElementById(hash.slice(1))?.scrollIntoView({ block: 'start' })
    }
  }, [hash])
  function sessionMeta(item) {
    const date = new Date(now)
    date.setDate(date.getDate() - item.daysAgo)
    return `${date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })} · ${item.duration} min`
  }
  const viewAll = title => <Button type="link" size="small" onClick={() => setDetails({ title, items: title === 'Upcoming Lessons' ? dashboardPreview.lessons : dashboardPreview.vocabulary })}>View all</Button>

  return <>
    <Row gutter={[token.margin, token.margin]}>
      <Col xs={24} md={12} xl={8}>
        <Card className="overview-panel" id="upcoming-lessons">
          <PanelHeading title="Upcoming Lessons" action={viewAll('Upcoming Lessons')} />
          {dashboardPreview.lessons.map((item, index) => <PreviewRow key={item.title} item={item} last={index === 2} onOpen={() => setDetails({ title: item.title, description: item.description, lesson: true })} />)}
        </Card>
      </Col>
      <Col xs={24} md={12} xl={8}>
        <Card className="overview-panel">
          <PanelHeading title="Recent Sessions" action={<Link to={paths.sessions} style={{ fontSize: token.fontSizeSM }}>View all</Link>} />
          {dashboardPreview.sessions.map((item, index) => <PreviewRow key={item.title} item={item} meta={sessionMeta(item)} score={item.score} last={index === 3} onOpen={() => setDetails({ title: item.title, description: `${sessionMeta(item)} · Speaking score ${item.score}%` })} />)}
        </Card>
      </Col>
      <Col xs={24} xl={8}>
        <Card className="overview-panel" id="vocabulary-progress">
          <PanelHeading title="Vocabulary Progress" action={viewAll('Vocabulary Progress')} />
          <DistributionChart data={dashboardPreview.vocabulary} value="342" caption="words learned" small label="Sample vocabulary: 342 words, nouns 42%, verbs 28%, adjectives 18%, phrases 12%" />
          <Card size="small" style={{ marginTop: token.marginSM }}>
            <Flex align="center" gap="small">
              <Avatar icon={<FireFilled />} style={{ ...semanticTone(token, 'warning'), flexShrink: 0 }} />
              <Flex vertical gap={token.marginXXS}>
                <Typography.Text strong style={{ fontSize: token.fontSizeSM }}>7 day streak</Typography.Text>
                <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Keep practicing to build your streak!</Typography.Text>
              </Flex>
            </Flex>
          </Card>
        </Card>
      </Col>
    </Row>
    <Modal title={details?.title} open={Boolean(details)} onCancel={() => setDetails(null)} footer={details?.lesson ? <Button type="primary" loading={creating} onClick={onStart}>Start a new conversation</Button> : <Button onClick={() => setDetails(null)}>Close</Button>}>
      <Flex vertical gap="middle">
        <Typography.Text type="secondary">Sample content for the dashboard preview.</Typography.Text>
        {details?.description && <Typography.Paragraph>{details.description}</Typography.Paragraph>}
        {details?.items?.map(item => <Flex vertical gap="small" key={item.title || item.name}>
          <Typography.Text strong>{item.title || `${item.name} · ${item.value}%`}</Typography.Text>
          <Typography.Text type="secondary">{item.description}</Typography.Text>
        </Flex>)}
        {details?.lesson && <Typography.Text>A new conversation opens with Mira so you can practice. The preview schedule is illustrative.</Typography.Text>}
      </Flex>
    </Modal>
  </>
}
