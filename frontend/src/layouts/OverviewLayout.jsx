import { AudioOutlined, BookOutlined, HomeOutlined, SettingOutlined, SnippetsOutlined } from '@ant-design/icons'
import { Flex, Grid, Layout, Menu, Typography, theme } from 'antd'
import { Link } from 'react-router'
import { paths } from '../app/paths'
import { shellDimensions } from '../theme/designSystem'

const items = [
  { key: paths.dashboard, icon: <HomeOutlined />, label: <Link to={paths.dashboard}>Dashboard</Link> },
  { key: paths.sessions, icon: <AudioOutlined />, label: <Link to={paths.sessions}>Sessions</Link> },
  { key: 'lessons', icon: <BookOutlined />, label: <Link to={`${paths.dashboard}#upcoming-lessons`}>Lessons</Link> },
  { key: 'vocabulary', icon: <SnippetsOutlined />, label: <Link to={`${paths.dashboard}#vocabulary-progress`}>Vocabulary</Link> },
  { key: 'settings', icon: <SettingOutlined />, label: 'Settings', title: 'Settings — coming soon', disabled: true },
]

export default function OverviewLayout({ selected, busy, children }) {
  const screens = Grid.useBreakpoint()
  const mobile = screens.sm === false
  const collapsed = selected === paths.sessions || screens.lg === false
  const { token } = theme.useToken()

  return <Layout className="app-shell">
    {!mobile && <Layout.Sider theme="light" width={shellDimensions.sidebar} collapsed={collapsed} collapsedWidth={shellDimensions.collapsedSidebar} trigger={null} className="overview-sider" style={{ borderInlineEnd: `${token.lineWidth}px solid ${token.colorBorderSecondary}` }}>
      <Flex vertical className="overview-sider-content">
        <Flex align="center" justify={collapsed ? 'center' : 'flex-start'} gap="middle" className="overview-brand" style={{ minHeight: shellDimensions.header, paddingInline: collapsed ? token.paddingSM : token.paddingLG }}>
          <BookOutlined style={{ color: token.colorPrimary, fontSize: token.fontSizeLG }} aria-hidden="true" />
          {!collapsed && <Typography.Text strong style={{ fontSize: token.fontSizeLG }}>English Learning</Typography.Text>}
        </Flex>
        <Menu mode="inline" selectedKeys={[selected]} items={items} style={{ borderInlineEnd: 0 }} />
      </Flex>
    </Layout.Sider>}
    <Layout className="overview-main">
      <Layout.Content className="overview-content" aria-busy={busy}>{children}</Layout.Content>
      {mobile && <Menu mode="horizontal" aria-label="Page navigation" selectedKeys={[selected]} items={items.slice(0, 2)} />}
    </Layout>
  </Layout>
}
