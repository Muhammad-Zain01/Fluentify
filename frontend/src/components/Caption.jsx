import { Typography, theme } from 'antd'

// Small supporting text (metadata, captions, hints): 12px and secondary by default.
export default function Caption({ type = 'secondary', style, ...props }) {
  const { token } = theme.useToken()
  return <Typography.Text type={type} {...props} style={{ fontSize: token.fontSizeSM, ...style }} />
}
