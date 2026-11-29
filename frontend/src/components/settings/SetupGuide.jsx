import { CheckCircleFilled, ExclamationCircleOutlined, InfoCircleOutlined } from '@ant-design/icons'
import { Button, Collapse, Flex, Tag, Typography, theme } from 'antd'
import { useState } from 'react'
import { SETUP_STATES } from '../../features/settings/speechSetup'
import Caption from '../Caption'

function Step({ step, onAddKey }) {
  const { token } = theme.useToken()
  // done is null for things the app can't check.
  const [Icon, color, status] = step.done === true ? [CheckCircleFilled, token.colorSuccess, 'Done']
    : step.done === false ? [ExclamationCircleOutlined, token.colorWarning, 'Still needed']
      : [InfoCircleOutlined, token.colorTextTertiary, 'You need']
  return <Flex gap="small" align="flex-start">
    <Icon style={{ color, marginTop: token.marginXXS }} aria-label={status} />
    <Flex vertical gap={token.marginXXS} align="flex-start" className="setup-step">
      <Typography.Text>{step.label}</Typography.Text>
      {step.command && step.done !== true && <Typography.Text code copyable className="setup-command">{step.command}</Typography.Text>}
      {step.addKey && <Button size="small" onClick={onAddKey}>Add API key</Button>}
    </Flex>
  </Flex>
}

/** Every option for a speech job: whether it is ready and what it needs. */
export default function SetupGuide({ options, selected, onAddKey }) {
  const { token } = theme.useToken()
  // Until the learner opens or closes a panel, show the chosen option if it still needs something.
  const [chosen, setChosen] = useState(null)
  const unready = options.find(option => option.id === selected && (option.state === 'setup' || option.state === 'unsupported'))
  const open = chosen ?? (unready ? [unready.id] : [])

  return <Flex vertical gap={token.marginXS} style={{ padding: `${token.paddingSM}px ${token.padding}px` }}>
    <Typography.Text>What each option needs</Typography.Text>
    <Collapse size="small" activeKey={open} onChange={keys => setChosen([keys].flat())} items={options.map(option => ({
      key: option.id,
      label: <Flex justify="space-between" align="center" gap="small" wrap>
        <span>{option.name}{option.id === selected && <Caption> · In use</Caption>}</span>
        <Tag color={SETUP_STATES[option.state].color}>{SETUP_STATES[option.state].label}</Tag>
      </Flex>,
      children: <Flex vertical gap="small">
        {option.steps.map(step => <Step key={step.label} step={step} onAddKey={onAddKey} />)}
        <Caption>{option.note}</Caption>
        {option.id === 'local' && option.steps.some(step => step.command && step.done !== true)
          && <Caption>Run these in the backend folder unless a step says otherwise.</Caption>}
      </Flex>,
    }))} />
  </Flex>
}
