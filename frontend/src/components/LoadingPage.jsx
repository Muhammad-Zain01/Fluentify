import { Flex, Spin } from 'antd'

export default function LoadingPage() {
  return <Flex justify="center" align="center" className="page-loading" role="status" aria-label="Loading page"><Spin size="large" /></Flex>
}
