import { useLayoutEffect } from 'react'
import { App as AntApp, ConfigProvider, theme } from 'antd'
import { RouterProvider } from 'react-router/dom'
import { router } from './app/router'
import { appTheme, chartDimensions, chatDimensions, componentDefaults, pressable, shellDimensions } from './theme/designSystem'

function ThemedApplication() {
  const { token } = theme.useToken()
  // Set on the root element: drawers and modals render outside the app container.
  useLayoutEffect(() => {
    const variables = {
      '--press-depth': `${pressable.depth}px`,
      '--press-depth-sm': `${pressable.depthSmall}px`,
      '--press-edge': pressable.neutralEdge,
      '--press-edge-primary': token.colorPrimaryActive,
      '--press-edge-primary-soft': token.colorPrimaryBorder,
      '--press-edge-danger': token.colorErrorActive,
      '--press-edge-danger-soft': token.colorErrorBorder,
    }
    for (const [name, value] of Object.entries(variables)) document.documentElement.style.setProperty(name, value)
  }, [token])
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
