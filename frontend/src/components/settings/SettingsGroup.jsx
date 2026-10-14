import { Card, Divider, Flex, Typography, theme } from 'antd'
import { Children, Fragment } from 'react'
import Caption from '../Caption'

/** A titled list of settings rows on one card, split by hairlines. */
export function SettingsGroup({ id, title, children }) {
  const { token } = theme.useToken()
  const rows = Children.toArray(children)
  return <Flex vertical gap={token.marginXS} role="group" aria-labelledby={id}>
    <Typography.Title level={2} id={id} className="page-title settings-group-title" style={{ fontSize: token.fontSizeSM, color: token.colorTextSecondary }}>{title}</Typography.Title>
    <Card styles={{ body: { padding: 0 } }}>
      {rows.map((row, index) => <Fragment key={row.key}>
        {index > 0 && <Divider style={{ margin: 0 }} />}
        {row}
      </Fragment>)}
    </Card>
  </Flex>
}

/**
 * One setting: its name and a short hint on the left, the control on the right; stacks on phones.
 * `stacked` always puts a wide control (such as a text field) below the name.
 */
export function SettingsRow({ id, label, description, stacked = false, children }) {
  const { token } = theme.useToken()
  return <Flex align="center" justify="space-between" gap="middle" wrap className="settings-row" style={{ padding: `${token.paddingSM}px ${token.padding}px` }}>
    <Flex vertical className="settings-row-copy">
      <Typography.Text id={id}>{label}</Typography.Text>
      {description && <Caption>{description}</Caption>}
    </Flex>
    <div className={stacked ? 'settings-row-control-block' : 'settings-row-control'}>{children}</div>
  </Flex>
}
