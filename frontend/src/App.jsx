import { App as AntApp, ConfigProvider } from 'antd'
import { RouterProvider } from 'react-router/dom'
import { router } from './app/router'

export default function App() {
  return <ConfigProvider><AntApp><RouterProvider router={router} /></AntApp></ConfigProvider>
}
