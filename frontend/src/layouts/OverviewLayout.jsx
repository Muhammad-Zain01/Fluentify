import { AudioOutlined, BookOutlined, HomeOutlined, PlusOutlined, SettingOutlined, SnippetsOutlined } from '@ant-design/icons'
import { App, Avatar, Button, Flex, Grid, Layout, Menu, Tooltip, Typography, theme } from 'antd'
import { useEffect } from 'react'
import { Link } from 'react-router'
import { paths } from '../app/paths'
import { useCreateSession } from '../features/sessions/useCreateSession'
import { semanticTone, shellDimensions } from '../theme/designSystem'

const primaryItems = [
  { key: paths.dashboard, icon: <HomeOutlined />, label: <Link to={paths.dashboard}>Dashboard</Link> },
  { key: paths.sessions, icon: <AudioOutlined />, label: <Link to={paths.sessions}>Sessions</Link> },
  { key: paths.vocabulary, icon: <SnippetsOutlined />, label: <Link to={paths.vocabulary}>Vocabulary</Link> },
]

const upcomingItems = [
  { key: 'lessons', icon: <BookOutlined />, label: 'Lessons', title: 'Lessons — coming soon', disabled: true },
]

const settingsItems = [
  { key: 'settings', icon: <SettingOutlined />, label: 'Settings', title: 'Settings — coming soon', disabled: true },
]

function NewSessionButton({ collapsed, block }) {
  const { message } = App.useApp()
  const { creating, error, startNewSession } = useCreateSession()
  useEffect(() => { if (error) message.error(error) }, [error, message])
  const button = <Button type="primary" block={block} icon={<PlusOutlined />} loading={creating} aria-label="New session" onClick={() => { void startNewSession() }}>
    {!collapsed && 'New session'}
  </Button>
  return collapsed ? <Tooltip title="New session" placement="right">{button}</Tooltip> : button
}

// Shared by overview pages and the practice chat, which always shows it collapsed.
export function AppSidebar({ selected, collapsed }) {
  const { token } = theme.useToken()
  const brandTone = semanticTone(token)
  const navItems = collapsed ? [...primaryItems, ...upcomingItems]
    : [...primaryItems, { type: 'group', key: 'soon', label: 'Coming soon', children: upcomingItems }]

  return <Layout.Sider theme="light" width={shellDimensions.sidebar} collapsed={collapsed} collapsedWidth={shellDimensions.collapsedSidebar} trigger={null} className="overview-sider" style={{ borderInlineEnd: `${token.lineWidth}px solid ${token.colorBorderSecondary}` }}>
    <Flex vertical className="overview-sider-content" style={{ paddingBlock: token.paddingSM }}>
      <Flex align="center" justify={collapsed ? 'center' : 'flex-start'} gap="small" className="overview-brand" style={{ minHeight: token.controlHeightLG, paddingInline: collapsed ? 0 : token.paddingSM }}>
        <Avatar shape="square" size={token.controlHeight} icon={<BookOutlined />} style={{ ...brandTone, flexShrink: 0 }} aria-hidden="true" />
        {!collapsed && <Typography.Text strong style={{ fontSize: token.fontSizeLG }}>English Learning</Typography.Text>}
      </Flex>
      <Flex justify="center" style={{ padding: `${token.paddingSM}px ${collapsed ? 0 : token.paddingSM}px` }}>
        <NewSessionButton collapsed={collapsed} block={!collapsed} />
      </Flex>
      <Menu mode="inline" aria-label="Main navigation" selectedKeys={[selected]} items={navItems} style={{ borderInlineEnd: 0 }} />
      <Menu mode="inline" aria-label="Settings" selectedKeys={[selected]} items={settingsItems} className="overview-sider-footer" style={{ borderInlineEnd: 0 }} />
    </Flex>
  </Layout.Sider>
}

export default function OverviewLayout({ selected, busy, children }) {
  const screens = Grid.useBreakpoint()
  const mobile = screens.sm === false
  const collapsed = selected === paths.sessions || screens.lg === false
  const { token } = theme.useToken()

  return <Layout className="app-shell">
    {!mobile && <AppSidebar selected={selected} collapsed={collapsed} />}
    <Layout className="overview-main">
      <Layout.Content className="overview-content" aria-busy={busy}>{children}</Layout.Content>
      {mobile && <Flex align="center" gap="small" className="overview-mobile-nav" style={{ paddingInline: token.paddingSM, borderTop: `${token.lineWidth}px solid ${token.colorBorderSecondary}`, background: token.colorBgContainer }}>
        <Menu mode="horizontal" aria-label="Page navigation" selectedKeys={[selected]} items={primaryItems} style={{ flex: 1, minWidth: 0, borderBottom: 0 }} />
        <NewSessionButton collapsed />
      </Flex>}
    </Layout>
  </Layout>
}
