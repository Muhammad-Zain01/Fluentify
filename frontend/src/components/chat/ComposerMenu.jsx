import { AudioOutlined, DashboardOutlined, EditOutlined, PlusOutlined } from '@ant-design/icons'
import { Button, Dropdown, Tooltip } from 'antd'
import { SPEECH_SPEED_OPTIONS } from '../../features/settings/preferences'
import { useAudioInputs } from '../../features/settings/useAudioInputs'

/**
 * The composer's plus button: opens the text field, or changes the microphone
 * and the tutor's speaking speed for this and future sessions.
 */
export default function ComposerMenu({ audio, microphoneLocked, onType, onMicrophone, onSpeed, buttonProps }) {
  const [devices, refreshDevices] = useAudioInputs()
  // Keep a saved microphone listed even while it is unplugged.
  const microphones = devices.some(device => device.value === audio.microphone)
    ? devices : [...devices, { value: audio.microphone, label: 'Unavailable microphone' }]

  const items = [
    { key: 'type', icon: <EditOutlined />, label: 'Type a message' },
    { type: 'divider' },
    {
      key: 'microphone', icon: <AudioOutlined />, label: 'Microphone', disabled: microphoneLocked,
      extra: microphoneLocked ? 'After reply' : undefined,
      children: microphones.map(device => ({ key: `microphone:${device.value}`, label: device.label })),
    },
    {
      key: 'speed', icon: <DashboardOutlined />, label: 'Tutor speed', extra: `${audio.speechSpeed}×`,
      children: SPEECH_SPEED_OPTIONS.map(option => ({ key: `speed:${option.value}`, label: option.label })),
    },
  ]

  function select({ key }) {
    const [kind, value] = key.split(/:(.*)/s)
    if (kind === 'type') onType()
    else if (kind === 'microphone') onMicrophone(value, microphones.find(device => device.value === value)?.label)
    else if (kind === 'speed') onSpeed(Number(value))
  }

  return <Tooltip title="Type, microphone and speed">
    <Dropdown trigger={['click']} placement="topLeft" onOpenChange={open => { if (open) void refreshDevices() }}
      menu={{ items, selectable: true, selectedKeys: [`microphone:${audio.microphone}`, `speed:${audio.speechSpeed}`], onClick: select }}>
      <Button type="text" shape="circle" icon={<PlusOutlined />} aria-label="Message and audio options" aria-haspopup="menu" {...buttonProps} />
    </Dropdown>
  </Tooltip>
}
