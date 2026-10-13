import { PlusOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Empty, Flex, Skeleton, Typography, theme } from 'antd'
import { Link } from 'react-router'
import { paths } from '../../app/paths'
import { typeLabel } from '../../features/vocabulary/presentation'
import { useActiveVocabulary } from '../../features/vocabulary/useActiveVocabulary'
import PerformancePanel from './PerformancePanel'

function ActiveVocabulary({ styles }) {
  const { token } = theme.useToken()
  const { items, total, loading, error } = useActiveVocabulary()
  const viewAll = <Link to={`${paths.vocabulary}?status=active`} style={{ fontSize: token.fontSizeSM }}>{total > items.length ? `View all ${total}` : 'Manage'}</Link>

  return <Card title="Key Vocabulary" extra={!loading && !error && items.length > 0 && viewAll} styles={styles}>
    {loading
      ? <Skeleton active title={false} paragraph={{ rows: 3 }} />
      : error
        ? <Alert type="warning" showIcon title={error} />
        : !items.length
          ? <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} styles={{ image: { height: token.controlHeightLG } }}
            description={<Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Choose words to practice and Mira will use them in your conversations.</Typography.Text>}>
            <Link to={paths.vocabulary}><Button size="small" icon={<PlusOutlined />}>Add vocabulary</Button></Link>
          </Empty>
          : <Flex vertical gap={token.marginSM} role="list" aria-label="Vocabulary you are practicing">
            {items.map(item => <Flex vertical key={item.id} role="listitem" className="vocabulary-row">
              <Flex align="baseline" gap="small" wrap>
                <Typography.Text strong>{item.term}</Typography.Text>
                <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{item.part_of_speech || typeLabel(item.item_type).toLowerCase()}</Typography.Text>
              </Flex>
              <Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>{item.definition}</Typography.Text>
            </Flex>)}
          </Flex>}
  </Card>
}

export default function LessonPanels({ performance, messages }) {
  const { token } = theme.useToken()
  const panelStyle = { header: { borderBottom: 0, minHeight: token.controlHeightLG }, title: { whiteSpace: 'normal', overflowWrap: 'anywhere' }, body: { paddingTop: 0, paddingBottom: token.paddingSM } }

  return <Flex vertical gap={token.marginSM} className="lesson-panels">
    <PerformancePanel performance={performance} messages={messages} styles={panelStyle} />
    <ActiveVocabulary styles={panelStyle} />
  </Flex>
}
