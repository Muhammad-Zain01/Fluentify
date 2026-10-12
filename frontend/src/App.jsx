import { App as AntApp, ConfigProvider } from 'antd'
import AppShell from './components/AppShell'

export default function App() {
  return <ConfigProvider><AntApp><AppShell /></AntApp></ConfigProvider>
}
