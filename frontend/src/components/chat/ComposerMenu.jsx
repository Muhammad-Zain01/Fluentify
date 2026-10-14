import { AudioOutlined, DashboardOutlined, EditOutlined, PlusOutlined } from '@ant-design/icons'
import { Button, Divider, Dropdown, Flex, Tooltip, theme } from 'antd'
import { cloneElement, useState } from 'react'
import { SPEECH_SPEED_OPTIONS } from '../../features/settings/preferences'
import { useAudioInputs } from '../../features/settings/useAudioInputs'
import Caption from '../Caption'
import MicGainControl from './MicGainControl'

/** A menu entry with its current value on the right. */
function MenuLabel({ label, value }) {
  return <Flex justify="space-between" gap="middle" component="span">
    <span>{label}</span>
    {value && <Caption>{value}</Caption>}
  </Flex>
}

/**
 * The composer's plus button: opens the text field, or changes the microphone
 * and the tutor's speaking speed for this and future sessions.
 */
export default function ComposerMenu({ audio, microphoneLocked, micLive, getMicLevel, onType, onMicrophone, onSpeed, onGain, buttonProps }) {
  const { token } = theme.useToken()
  const [devices, refreshDevices] = useAudioInputs()
  const [open, setOpen] = useState(false)
  // Keep a saved microphone listed even while it is unplugged.
  const microphones = devices.some(device => device.value === audio.microphone)
    ? devices : [...devices, { value: audio.microphone, label: 'Unavailable microphone' }]

  const items = [
    { key: 'type', icon: <EditOutlined />, label: 'Type a message' },
    { type: 'divider' },
    {
      key: 'microphone', icon: <AudioOutlined />, disabled: microphoneLocked,
      label: <MenuLabel label="Microphone" value={microphoneLocked ? 'After reply' : undefined} />,
      children: microphones.map(device => ({ key: `microphone:${device.value}`, label: device.label })),
    },
    {
      key: 'speed', icon: <DashboardOutlined />, label: <MenuLabel label="Tutor speed" value={`${audio.speechSpeed}×`} />,
      children: SPEECH_SPEED_OPTIONS.map(option => ({ key: `speed:${option.value}`, label: option.label })),
    },
  ]

  function select({ key }) {
    const [kind, value] = key.split(/:(.*)/s)
    if (kind === 'type') onType()
    else if (kind === 'microphone') onMicrophone(value, microphones.find(device => device.value === value)?.label)
    else if (kind === 'speed') onSpeed(Number(value))
  }

  function toggle(next) {
    setOpen(next)
    if (next) void refreshDevices()
  }

  // The tooltip would cover the open menu.
  return <Tooltip title="Type, microphone, gain and speed" open={open ? false : undefined}>
    <Dropdown trigger={['click']} placement="topLeft" open={open} onOpenChange={toggle}
      popupRender={menu => <Flex vertical style={{ background: token.colorBgElevated, borderRadius: token.borderRadiusLG, boxShadow: token.boxShadowSecondary }}>
        {cloneElement(menu, { style: { boxShadow: 'none' } })}
        <Divider style={{ margin: 0 }} />
        <MicGainControl gain={audio.micGain} onGain={onGain} microphone={audio.microphone} open={open} live={micLive} getLiveLevel={getMicLevel} />
      </Flex>}
      menu={{ items, selectable: true, selectedKeys: [`microphone:${audio.microphone}`, `speed:${audio.speechSpeed}`], onClick: select }}>
      <Button type="text" shape="circle" icon={<PlusOutlined />} aria-label="Message and audio options" aria-haspopup="menu" {...buttonProps} />
    </Dropdown>
  </Tooltip>
}
