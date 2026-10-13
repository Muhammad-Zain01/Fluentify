import { AudioOutlined, HomeOutlined } from '@ant-design/icons'
import { Grid, Layout, Menu, theme } from 'antd'
import { Link } from 'react-router'
import { paths } from '../app/paths'
import { shellDimensions } from '../theme/designSystem'

const items = [
  { key: paths.dashboard, icon: <HomeOutlined />, label: <Link to={paths.dashboard}>Dashboard</Link> },
  { key: paths.sessions, icon: <AudioOutlined />, label: <Link to={paths.sessions}>Sessions</Link> },
]

export default function PracticeLayout({ children }) {
  const { token } = theme.useToken()
  const mobile = Grid.useBreakpoint().sm === false
  return <Layout className="lesson-shell">
    {!mobile && <Layout.Sider theme="light" collapsed collapsedWidth={shellDimensions.collapsedSidebar} trigger={null} className="overview-sider" style={{ borderInlineEnd: `${token.lineWidth}px solid ${token.colorBorderSecondary}` }}>
      <Menu mode="inline" selectedKeys={[paths.sessions]} items={items} style={{ borderInlineEnd: 0, marginTop: token.margin }} />
    </Layout.Sider>}
    <Layout.Content className="lesson-content">{children}</Layout.Content>
  </Layout>
}
