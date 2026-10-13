import { theme } from 'antd'
import { chatDimensions } from '../../theme/designSystem'

// A status animation, not measured microphone amplitude.
const heights = [8, 14, 24, 32, 18, 28, 12, 20, 30, 16, 10, 26, 34, 22, 12, 28, 18, 32, 14, 24, 10, 20, 30, 16, 8]

export default function VoiceWaveform({ active = false, muted = false, mirrored = false }) {
  const { token } = theme.useToken()
  const bars = mirrored ? [...heights].reverse() : heights
  return <svg className="voice-waveform" data-active={active}
    width={chatDimensions.waveformWidth} height={chatDimensions.waveformHeight}
    viewBox="0 0 160 40" preserveAspectRatio="none" fill="none" stroke={muted ? token.colorTextQuaternary : token.colorPrimary}
    strokeWidth="3" strokeLinecap="round" aria-hidden="true" focusable="false">
    {bars.map((height, index) => <line key={index} className="voice-waveform-bar"
      x1={8 + index * 6} x2={8 + index * 6}
      y1={20 - height / 2} y2={20 + height / 2}
      opacity={0.4 + height / 70}
      style={{ '--wave-delay': `${-index * 55}ms` }} />)}
  </svg>
}
