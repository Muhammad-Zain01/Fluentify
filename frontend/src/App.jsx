import { App as AntApp, ConfigProvider, theme } from 'antd'
import { RouterProvider } from 'react-router/dom'
import { router } from './app/router'
import { appTheme, chartDimensions, chatDimensions, componentDefaults, shellDimensions } from './theme/designSystem'

function ThemedApplication() {
  const { token } = theme.useToken()
  return <AntApp style={{
    '--page-padding': `${token.paddingXL}px`,
    '--space-sm': `${token.paddingSM}px`,
    '--space': `${token.padding}px`,
    '--space-lg': `${token.paddingLG}px`,
    '--page-width': `${shellDimensions.content}px`,
    '--chart-height': `${chartDimensions.plotHeight}px`,
    '--chat-width': `${chatDimensions.width}px`,
    '--chat-height': `${chatDimensions.height}px`,
    '--space-xs': `${token.paddingXS}px`,
  }}><RouterProvider router={router} /></AntApp>
}

export default function App() {
  return <ConfigProvider theme={appTheme} {...componentDefaults}><ThemedApplication /></ConfigProvider>
}
