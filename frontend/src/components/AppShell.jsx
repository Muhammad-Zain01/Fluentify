import { useState } from 'react'
import { AppstoreOutlined, MessageOutlined } from '@ant-design/icons'
import { Flex, Layout, Menu, Typography } from 'antd'
import DashboardPage from './DashboardPage'
import PracticePage from './PracticePage'
import SessionsPage from './SessionsPage'

const navigationItems = [
  { key: 'dashboard', icon: <AppstoreOutlined />, label: 'Dashboard' },
  { key: 'sessions', icon: <MessageOutlined />, label: 'Sessions' },
]

export default function AppShell() {
  const [page, setPage] = useState('dashboard')

  function openPage(nextPage) {
    setPage(nextPage)
  }

  const collapsed = page === 'chat'

  return <Layout className="app-shell">
    <Layout.Sider
      width={240}
      collapsed={collapsed}
      collapsedWidth={64}
      trigger={null}
      className="app-sider"
    >
      <Flex vertical gap="large" className="sider-inner">
        {!collapsed && <Typography.Title level={4} className="sider-brand">Mira English</Typography.Title>}
        <Menu
          mode="inline"
          inlineCollapsed={collapsed}
          selectedKeys={[page]}
          items={navigationItems}
          onClick={({ key }) => openPage(key)}
        />
      </Flex>
    </Layout.Sider>
    <Layout>
      <Layout.Content className={`app-content${page === 'chat' ? ' app-content-chat' : ''}`}>
        {page === 'dashboard' && <DashboardPage onOpenSessions={() => openPage('sessions')} />}
        {page === 'sessions' && <SessionsPage onNewSession={() => openPage('chat')} />}
        {page === 'chat' && <PracticePage onBack={() => openPage('dashboard')} />}
      </Layout.Content>
    </Layout>
  </Layout>
}
