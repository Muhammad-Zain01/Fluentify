import { Flex, Spin } from 'antd'
import { Outlet, useLocation, useMatch, useNavigation } from 'react-router'
import { paths } from '../app/paths'
import { useRouteMeta } from '../app/useRouteMeta'
import OverviewLayout from './OverviewLayout'
import PracticeLayout from './PracticeLayout'

export default function AppLayout() {
  const { pathname } = useLocation()
  const navigation = useNavigation()
  const chatRoute = useMatch(`${paths.sessions}/:sessionId`)
  const lessonRoute = useMatch(`${paths.lessons}/:lessonId/:sessionId`)
  useRouteMeta()

  if (chatRoute) return <PracticeLayout><Outlet /></PracticeLayout>
  if (lessonRoute) return <PracticeLayout selected={paths.lessons}><Outlet /></PracticeLayout>

  const busy = navigation.state !== 'idle'
  return <OverviewLayout selected={pathname} busy={busy}>
    {busy && <Flex justify="center" className="route-loading" role="status" aria-label="Loading page"><Spin /></Flex>}
    <Outlet />
  </OverviewLayout>
}
