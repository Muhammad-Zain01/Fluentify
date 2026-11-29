import { AppstoreOutlined, MessageOutlined } from '@ant-design/icons'
import { Flex, Grid, Layout, Menu, Spin, theme } from 'antd'
import { Link, Outlet, useLocation, useMatch, useNavigation } from 'react-router'
import { paths } from '../app/paths'
import { useRouteMeta } from '../app/useRouteMeta'
import BrandLogo from './BrandLogo'
import OverviewLayout from './OverviewLayout'
import PracticeLayout from './PracticeLayout'

const navigationItems = [
  { key: paths.dashboard, icon: <AppstoreOutlined />, label: <Link to={paths.dashboard}>Dashboard</Link> },
  { key: paths.sessions, icon: <MessageOutlined />, label: <Link to={paths.sessions}>Sessions</Link> },
]

export default function AppLayout() {
  const { pathname } = useLocation()
  const navigation = useNavigation()
  const chatRoute = useMatch(`${paths.sessions}/:sessionId`)
  const lessonRoute = useMatch(`${paths.lessons}/:lessonId/:sessionId`)
  const screens = Grid.useBreakpoint()
  const { token } = theme.useToken()
  useRouteMeta()
  const collapsed = Boolean(chatRoute) || screens.md === false
  const selected = pathname.startsWith(paths.sessions) ? paths.sessions : pathname.startsWith(paths.lessons) ? paths.lessons : pathname

  if ([paths.dashboard, paths.sessions, paths.lessons, paths.vocabulary, paths.personal, paths.memory, paths.settings].includes(pathname)) {
    return <OverviewLayout selected={selected} busy={navigation.state !== 'idle'}>
      {navigation.state !== 'idle' && <Flex justify="center" className="route-loading" role="status" aria-label="Loading page"><Spin /></Flex>}
      <Outlet />
    </OverviewLayout>
  }

  if (chatRoute) return <PracticeLayout><Outlet /></PracticeLayout>
  if (lessonRoute) return <PracticeLayout selected={paths.lessons}><Outlet /></PracticeLayout>

  return <Layout className="app-shell">
    {!(chatRoute && screens.sm === false) && <Layout.Sider width={240} collapsed={collapsed} collapsedWidth={64} trigger={null} className="app-sider">
      <Flex vertical gap="large" className="sider-inner" style={collapsed ? { paddingInline: 0 } : undefined}>
        <Flex justify="center"><BrandLogo collapsed={collapsed} height={collapsed ? token.controlHeight : token.controlHeightLG} /></Flex>
        <Menu mode="inline" selectedKeys={[selected]} items={navigationItems} />
      </Flex>
    </Layout.Sider>}
    <Layout>
      <Layout.Content
        className={`app-content${chatRoute ? ' app-content-chat' : ''}`}
        style={{ background: token.colorBgLayout }}
        aria-busy={navigation.state !== 'idle'}
      >
        {navigation.state !== 'idle' && <Flex justify="center" className="route-loading" role="status" aria-label="Loading page"><Spin /></Flex>}
        <Outlet />
      </Layout.Content>
    </Layout>
  </Layout>
}
