import { Button, Flex, Result } from 'antd'
import { isRouteErrorResponse, useNavigate, useRevalidator, useRouteError } from 'react-router'
import { paths } from '../app/paths'
import NotFoundPage from './NotFoundPage'

export default function RouteErrorPage() {
  const error = useRouteError()
  const navigate = useNavigate()
  const revalidator = useRevalidator()
  if (isRouteErrorResponse(error) && error.status === 404) return <NotFoundPage />
  const description = error instanceof Error ? error.message : 'Please try again.'
  return <Result status="error" title="Unable to load this page" subTitle={description} extra={
    <Flex justify="center" gap="small" wrap>
      <Button type="primary" loading={revalidator.state === 'loading'} onClick={() => { void revalidator.revalidate() }}>Try again</Button>
      <Button onClick={() => navigate(paths.dashboard)}>Back to dashboard</Button>
    </Flex>
  } />
}
