import { Card, Flex, Progress, Spin, Typography, theme } from 'antd'
import { useEffect, useState } from 'react'
import Caption from '../Caption'

// Reports usually finish in under a minute; the bar eases towards, but never reaches, the end.
const TYPICAL_SECONDS = 30

function elapsedSeconds(since) {
  const start = since ? new Date(since).getTime() : NaN
  return Number.isFinite(start) ? Math.max(0, Math.floor((Date.now() - start) / 1000)) : 0
}

/** "0:07", "1:23". */
function clock(seconds) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

/** Shown while a weekly report is generating: what is happening, time so far, and an estimated bar. */
export default function ReportGenerating({ startedAt }) {
  const { token } = theme.useToken()
  const [seconds, setSeconds] = useState(() => elapsedSeconds(startedAt))
  useEffect(() => {
    const timer = setInterval(() => setSeconds(elapsedSeconds(startedAt)), 1000)
    return () => clearInterval(timer)
  }, [startedAt])
  const percent = Math.round(95 * (1 - Math.exp(-seconds / TYPICAL_SECONDS)))
  const slow = seconds > 90
  return <Card role="status" aria-live="polite" styles={{ body: { padding: token.padding } }}>
    <Flex vertical gap={token.marginSM}>
      <Flex align="center" gap={token.marginSM}>
        <Spin />
        <Flex vertical style={{ flex: 1, minWidth: 0 }}>
          <Typography.Text strong>Generating your weekly report</Typography.Text>
          <Caption>
            {slow ? 'Taking a little longer than usual. It will appear here when it is ready.' : 'Mira is reviewing your last 7 days of conversations. You can keep using the app.'}
          </Caption>
        </Flex>
        <Typography.Text type="secondary" style={{ fontVariantNumeric: 'tabular-nums', flexShrink: 0 }} aria-label={`${seconds} seconds so far`}>
          {clock(seconds)}
        </Typography.Text>
      </Flex>
      <Progress percent={percent} status="active" showInfo={false} size="small" style={{ margin: 0 }} aria-hidden="true" />
    </Flex>
  </Card>
}
