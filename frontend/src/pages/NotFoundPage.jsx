import { Button, Result } from 'antd'
import { useNavigate } from 'react-router'
import { paths } from '../app/paths'

export default function NotFoundPage() {
  const navigate = useNavigate()
  return <Result status="404" title="Page not found" subTitle="This page or session could not be found."
    extra={<Button type="primary" onClick={() => navigate(paths.sessions)}>Open sessions</Button>} />
}
