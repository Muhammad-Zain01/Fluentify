import { AudioOutlined, ReadFilled, HomeOutlined, MenuOutlined, RiseOutlined, SearchOutlined, UserOutlined } from '@ant-design/icons'
import { Avatar, Button, Card, Drawer, Flex, Grid, Input, Layout, Menu, Tag, Typography, theme } from 'antd'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { paths } from '../app/paths'
import { shellDimensions } from '../theme/designSystem'

const items = [
  { key: paths.dashboard, icon: <HomeOutlined />, label: <Link to={paths.dashboard}>Dashboard</Link> },
  { key: paths.sessions, icon: <AudioOutlined />, label: <Link to={paths.sessions}>Sessions</Link> },
]

export default function OverviewLayout({ selected, busy, children }) {
  const screens = Grid.useBreakpoint()
  const mobile = screens.sm === false
  const [navigationOpen, setNavigationOpen] = useState(false)
  const collapsed = selected === paths.sessions || screens.lg === false
  const navigate = useNavigate()
  const { token } = theme.useToken()

  return <Layout className="app-shell">
    {!mobile && <Layout.Sider theme="light" width={shellDimensions.sidebar} collapsed={collapsed} collapsedWidth={shellDimensions.collapsedSidebar} trigger={null} className="overview-sider" style={{ borderInlineEnd: `${token.lineWidth}px solid ${token.colorBorderSecondary}` }}>
      <Flex vertical className="overview-sider-content">
        <Flex align="center" justify={collapsed ? 'center' : 'flex-start'} gap="middle" className="overview-brand" style={{ minHeight: shellDimensions.header, paddingInline: collapsed ? token.paddingSM : token.paddingLG }}>
          <ReadFilled style={{ color: token.colorPrimary, fontSize: token.fontSizeHeading2 }} aria-hidden="true" />
          {!collapsed && <Flex vertical><Typography.Text strong style={{ fontSize: token.fontSizeLG }}>Mira English</Typography.Text><Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Speak a brighter you</Typography.Text></Flex>}
        </Flex>
        <Menu mode="inline" selectedKeys={[selected]} items={items} style={{ borderInlineEnd: 0 }} />
        {!collapsed && <Card className="sidebar-encouragement" variant="borderless" style={{ background: token.colorPrimaryBg }}>
          <Flex vertical align="center" gap="middle">
            <RiseOutlined style={{ color: token.colorPrimary, fontSize: token.fontSizeHeading1 }} aria-hidden="true" />
            <Typography.Text strong>Keep going!</Typography.Text>
            <Typography.Text type="secondary" style={{ textAlign: 'center' }}>Consistent practice leads to real progress.</Typography.Text>
            <Button type="primary" block onClick={() => navigate(paths.sessions)}>Start a session</Button>
          </Flex>
        </Card>}
      </Flex>
    </Layout.Sider>}
    {mobile && <Drawer title="Mira English" placement="left" size={shellDimensions.sidebar} open={navigationOpen} onClose={() => setNavigationOpen(false)}>
      <Menu mode="inline" selectedKeys={[selected]} items={items} onClick={() => setNavigationOpen(false)} style={{ borderInlineEnd: 0 }} />
    </Drawer>}
    <Layout className="overview-main">
      <Layout.Header className="overview-topbar" style={{ borderBottom: `${token.lineWidth}px solid ${token.colorBorderSecondary}` }}>
        {mobile && <Button type="text" size="large" icon={<MenuOutlined />} aria-label="Open navigation" onClick={() => setNavigationOpen(true)} />}
        <Input.Search
          className="overview-global-search" size={screens.sm === false ? 'large' : 'middle'} prefix={<SearchOutlined />} allowClear variant="filled" enterButton="Search"
          placeholder="Search your conversations…" aria-label="Search all sessions"
          onSearch={value => navigate(`${paths.sessions}${value.trim() ? `?q=${encodeURIComponent(value.trim())}` : ''}`)}
        />
        <Flex align="center" gap="middle" className="overview-profile">
          <Tag color="processing">Local practice</Tag>
          <Avatar icon={<UserOutlined />} style={{ color: token.colorPrimary, background: token.colorPrimaryBg }} />
        </Flex>
      </Layout.Header>
      <Layout.Content className="overview-content" aria-busy={busy}>{children}</Layout.Content>
    </Layout>
  </Layout>
}
