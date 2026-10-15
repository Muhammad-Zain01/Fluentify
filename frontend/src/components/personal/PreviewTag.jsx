import { Tag, Tooltip } from 'antd'

/** Marks a card that still shows sample data. */
export default function PreviewTag() {
  return <Tooltip title="Sample data until progress tracking is built">
    <Tag bordered={false} style={{ marginInlineEnd: 0 }}>Preview</Tag>
  </Tooltip>
}
