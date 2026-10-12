import { AppstoreOutlined, MessageOutlined } from '@ant-design/icons'
import { Flex, Grid, Layout, Menu, Spin, Typography, theme } from 'antd'
import { Link, Outlet, useLocation, useMatch, useNavigation } from 'react-router'
import { paths } from '../app/paths'

const navigationItems = [
  { key: paths.dashboard, icon: <AppstoreOutlined />, label: <Link to={paths.dashboard}>Dashboard</Link> },
  { key: paths.sessions, icon: <MessageOutlined />, label: <Link to={paths.sessions}>Sessions</Link> },
]

export default function AppLayout() {
  const { pathname } = useLocation()
  const navigation = useNavigation()
  const chatRoute = useMatch(`${paths.sessions}/:sessionId`)
  const screens = Grid.useBreakpoint()
  const { token } = theme.useToken()
  const collapsed = Boolean(chatRoute) || screens.md === false
  const selected = pathname.startsWith(paths.sessions) ? paths.sessions : pathname

  return <Layout className="app-shell">
    <Layout.Sider width={240} collapsed={collapsed} collapsedWidth={64} trigger={null} className="app-sider">
      <Flex vertical gap="large" className="sider-inner">
        {!collapsed && <Typography.Title level={4} className="sider-brand">Mira English</Typography.Title>}
        <Menu mode="inline" selectedKeys={[selected]} items={navigationItems} />
      </Flex>
    </Layout.Sider>
    <Layout>
      <Layout.Content
        className={`app-content${chatRoute ? ' app-content-chat' : ''}`}
        style={{ background: chatRoute ? token.colorBgContainer : token.colorBgLayout }}
        aria-busy={navigation.state !== 'idle'}
      >
        {navigation.state !== 'idle' && <Flex justify="center" className="route-loading" role="status" aria-label="Loading page"><Spin /></Flex>}
        <Outlet />
      </Layout.Content>
    </Layout>
  </Layout>
}
