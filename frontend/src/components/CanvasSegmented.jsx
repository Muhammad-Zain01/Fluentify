import { ConfigProvider, Segmented, theme } from 'antd'
import { canvasSegmentedTheme } from '../theme/designSystem'

/** A Segmented control for the page canvas: a white, outlined track so it does not sink into the background. */
export default function CanvasSegmented({ style, ...props }) {
  const { token } = theme.useToken()
  return <ConfigProvider theme={canvasSegmentedTheme}>
    <Segmented {...props} style={{ border: `${token.lineWidth}px solid ${token.colorBorderSecondary}`, boxShadow: token.boxShadowTertiary, ...style }} />
  </ConfigProvider>
}
