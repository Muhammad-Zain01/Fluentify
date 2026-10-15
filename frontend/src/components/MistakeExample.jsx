import { CheckCircleFilled, CloseCircleFilled } from '@ant-design/icons'
import { Flex, Typography, theme } from 'antd'
import Caption from './Caption'

/** What the learner said (struck through), the better version, and why. */
export default function MistakeExample({ said, better, why, children }) {
  const { token } = theme.useToken()
  return <Flex vertical gap={token.marginXS} className="mistake-detail">
    <Flex gap={token.marginXS} align="baseline">
      <CloseCircleFilled style={{ color: token.colorErrorText, flexShrink: 0 }} aria-label="You said" />
      <Typography.Text type="secondary" delete>{said}</Typography.Text>
    </Flex>
    <Flex gap={token.marginXS} align="baseline">
      <CheckCircleFilled style={{ color: token.colorSuccess, flexShrink: 0 }} aria-label="Better" />
      <Typography.Text strong>{better}</Typography.Text>
    </Flex>
    {why && <Caption style={{ paddingInlineStart: token.fontSize + token.marginXS }}>{why}</Caption>}
    {children}
  </Flex>
}
