import { AudioOutlined, BellOutlined, BookOutlined, DownOutlined, HomeFilled, MenuOutlined, ReadFilled, SearchOutlined, SettingOutlined, SnippetsOutlined } from '@ant-design/icons'
import { App, Button, ConfigProvider, Drawer, Flex, Grid, Input, Layout, Menu, Tooltip, Typography, theme } from 'antd'
import { useState } from 'react'
import { Link } from 'react-router'
import { paths } from '../app/paths'
import { ReferenceAvatar } from '../components/chat/ReferenceAssets'
import { lessonTheme } from '../theme/designSystem'

export default function PracticeLayout({ children }) {
  const { token } = theme.useToken()
  const { message } = App.useApp()
  const screens = Grid.useBreakpoint()
  const mobile = screens.sm === false
  const [open, setOpen] = useState(false)
  const items = [
    { key: paths.dashboard, icon: <HomeFilled />, label: <Link to={paths.dashboard}>Dashboard</Link> },
    { key: paths.sessions, icon: <AudioOutlined />, label: <Link to={paths.sessions}>Sessions</Link> },
    { key: 'lessons', icon: <BookOutlined />, label: 'Lessons — coming soon', disabled: true },
    { key: 'vocabulary', icon: <SnippetsOutlined />, label: 'Vocabulary — coming soon', disabled: true },
    { key: 'settings', icon: <SettingOutlined />, label: 'Settings — coming soon', disabled: true },
  ]
  return <ConfigProvider theme={lessonTheme}><Layout className="lesson-shell">
    {!mobile && <Layout.Sider theme="light" width={76} collapsed collapsedWidth={76} trigger={null} style={{ borderInlineEnd: `${token.lineWidth}px solid ${token.colorBorderSecondary}` }}>
      <Flex align="center" justify="center" style={{ height: 74 }}><ReadFilled style={{ fontSize: 32, color: token.colorPrimary }} /></Flex>
      <Menu mode="inline" selectedKeys={[paths.dashboard]} items={items} style={{ borderInlineEnd: 0 }} />
    </Layout.Sider>}
    {mobile && <Drawer title="Mira English" placement="left" open={open} onClose={() => setOpen(false)}><Menu items={items} onClick={() => setOpen(false)} /></Drawer>}
    <Layout className="lesson-main">
      <Layout.Header className="lesson-topbar" style={{ height: 74, background: token.colorBgContainer, borderBottom: `${token.lineWidth}px solid ${token.colorBorderSecondary}` }}>
        {mobile && <Button type="text" icon={<MenuOutlined />} aria-label="Open navigation" onClick={() => setOpen(true)} />}
        <Input prefix={<SearchOutlined />} variant="filled" placeholder="Search lessons, topics or vocabulary…" aria-label="Search lesson reference" className="lesson-search" size="large" onPressEnter={() => message.info('Lesson-library search is not connected yet. The panels show the supplied reference lesson.')} />
        {!mobile && <Flex align="center" gap="large">
          <Tooltip title="Notifications are not connected yet"><Button type="text" icon={<BellOutlined />} aria-label="Notifications" onClick={() => message.info('Notifications are not connected yet.')} /></Tooltip>
          <Tooltip title="Profile shown in the supplied design reference; not an authenticated account"><Flex gap="middle" align="center">
            <ReferenceAvatar profile />
            <Flex vertical><Typography.Text strong>Zain</Typography.Text><Typography.Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Free Plan</Typography.Text></Flex>
            <DownOutlined style={{ color: token.colorTextSecondary }} />
          </Flex></Tooltip>
        </Flex>}
      </Layout.Header>
      <Layout.Content className="lesson-content">{children}</Layout.Content>
    </Layout>
  </Layout></ConfigProvider>
}
