import { ReloadOutlined, WalletOutlined } from '@ant-design/icons'
import { Button, Tooltip } from 'antd'
import MetricCard from './MetricCard'

const usd = value => value.toFixed(2)

/** OpenRouter credits for the configured API key, as a dashboard stat card in USD. */
export default function DashboardCreditsCard({ credits, loading, error, onRetry }) {
  const failed = !loading && Boolean(error)
  return <MetricCard
    title="OpenRouter Credits"
    icon={<WalletOutlined />}
    tone="success"
    loading={loading}
    value={failed ? '—' : credits ? usd(credits.remaining) : 0}
    suffix={failed ? undefined : 'USD'}
    caption={failed ? 'Credits are unavailable' : credits ? `${usd(credits.used)} USD used` : 'Loading usage…'}
    extra={failed ? <Tooltip title="Retry">
      <Button size="small" type="text" icon={<ReloadOutlined />} aria-label="Retry loading credits" onClick={onRetry} />
    </Tooltip> : undefined} />
}
