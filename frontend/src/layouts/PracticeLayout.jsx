import { Grid, Layout } from 'antd'
import { paths } from '../app/paths'
import { AppSidebar } from './OverviewLayout'

export default function PracticeLayout({ selected = paths.sessions, children }) {
  const mobile = Grid.useBreakpoint().sm === false
  return <Layout className="lesson-shell">
    {!mobile && <AppSidebar selected={selected} collapsed />}
    <Layout.Content className="lesson-content">{children}</Layout.Content>
  </Layout>
}
