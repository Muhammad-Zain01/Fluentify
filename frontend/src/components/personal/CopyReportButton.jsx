import { CopyOutlined } from '@ant-design/icons'
import { App, Button, Tooltip } from 'antd'
import { useState } from 'react'
import { reportMarkdown } from '../../features/progress/reportMarkdown'

export default function CopyReportButton({ report, history }) {
  const { message } = App.useApp()
  const [copying, setCopying] = useState(false)

  async function copy() {
    if (!report || copying) return
    setCopying(true)
    try {
      await navigator.clipboard.writeText(reportMarkdown(report, history))
      message.success('Report copied as Markdown')
    } catch {
      message.error('Could not copy the report. Allow clipboard access and try again.')
    } finally {
      setCopying(false)
    }
  }

  return <Tooltip title="Copy the report as Markdown, including metrics and summary, without next steps">
    <Button aria-label="Copy report" icon={<CopyOutlined />} loading={copying} disabled={report?.status !== 'completed'} onClick={() => { void copy() }}>
      Copy report
    </Button>
  </Tooltip>
}
