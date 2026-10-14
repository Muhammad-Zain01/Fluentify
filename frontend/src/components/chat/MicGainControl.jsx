import { AudioOutlined } from '@ant-design/icons'
import { Button, Flex, Progress, Slider, Typography, theme } from 'antd'
import { useEffect, useRef, useState } from 'react'
import { MIC_GAIN, levelAdvice, meterPercent } from '../../features/voice/micGain'
import { useMicPreview } from '../../features/voice/useMicPreview'
import Caption from '../Caption'

const METER_STEPS = 24
const HOLD_MS = 2500
// Bars fall back gently instead of flickering between words.
const DECAY = 0.85

const formatGain = value => `${value.toFixed(2).replace(/0$/, '')}×`

/**
 * Gain slider with a live level meter. During a conversation it shows the live
 * microphone; otherwise "Test" opens the chosen microphone just for the meter.
 */
export default function MicGainControl({ gain, onGain, microphone, open, live, getLiveLevel }) {
  const { token } = theme.useToken()
  const preview = useMicPreview(microphone, gain)
  const [meter, setMeter] = useState({ percent: 0, advice: levelAdvice(0) })
  const getLevel = live ? getLiveLevel : preview.status === 'on' ? preview.getLevel : null

  // The test microphone closes with the menu, and when the conversation's own microphone takes over.
  const { stop } = preview
  useEffect(() => {
    if (!open || live) stop()
  }, [open, live, stop])

  // The live reader is recreated on each chat render; keep one loop running and read the latest.
  const levelRef = useRef(getLevel)
  useEffect(() => { levelRef.current = getLevel })
  const metering = Boolean(getLevel)
  useEffect(() => {
    if (!metering) return undefined
    let frame
    let shown = 0
    let heldPeak = 0
    let heldAt = 0
    const tick = now => {
      const level = levelRef.current?.()
      if (level) {
        shown = Math.max(meterPercent(level.rms), shown * DECAY)
        if (level.peak >= heldPeak || now - heldAt > HOLD_MS) { heldPeak = level.peak; heldAt = now }
        setMeter({ percent: shown, advice: levelAdvice(heldPeak) })
      }
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [metering])

  const adviceColor = { loud: token.colorError, quiet: token.colorWarning, good: token.colorSuccess }[meter.advice.key] ?? token.colorTextSecondary
  // Green for speech, amber near the top, red where it would clip.
  const stepColors = Array.from({ length: METER_STEPS }, (_, index) => {
    const position = (index + 1) / METER_STEPS
    return position > 0.9 ? token.colorError : position > 0.75 ? token.colorWarning : token.colorSuccess
  })

  return <Flex vertical gap={token.marginXS} className="mic-gain-control" style={{ padding: `${token.paddingSM}px ${token.padding}px` }}>
    <Flex justify="space-between" align="center" gap="small">
      <Typography.Text id="mic-gain-label">Mic gain</Typography.Text>
      <Flex align="center" gap={token.marginXS}>
        {gain !== MIC_GAIN.default && <Button type="link" size="small" onClick={() => onGain(MIC_GAIN.default)} style={{ padding: 0, height: 'auto' }}>Reset</Button>}
        <Typography.Text type="secondary" style={{ fontVariantNumeric: 'tabular-nums' }}>{formatGain(gain)}</Typography.Text>
      </Flex>
    </Flex>
    <Slider min={MIC_GAIN.min} max={MIC_GAIN.max} step={MIC_GAIN.step} value={gain} onChange={onGain}
      tooltip={{ formatter: formatGain }} ariaLabelledByForHandle="mic-gain-label" style={{ margin: `0 ${token.marginXXS}px` }} />

    {metering ? <>
      <Progress steps={METER_STEPS} percent={Math.round(meter.percent)} showInfo={false} size={[6, 14]}
        strokeColor={stepColors} railColor={token.colorFillSecondary}
        aria-label="Microphone level" />
      <Flex justify="space-between" align="center" gap="small">
        <Caption role="status" style={{ color: adviceColor }}>{meter.advice.text}</Caption>
        {!live && <Button type="link" size="small" onClick={stop} style={{ padding: 0, height: 'auto' }}>Stop</Button>}
      </Flex>
    </> : <Flex justify="space-between" align="center" gap="small">
      <Caption type={preview.status === 'error' ? 'danger' : 'secondary'} role="status">
        {preview.status === 'error' ? 'Couldn’t open the microphone.' : 'Check your level'}
      </Caption>
      <Button size="small" icon={<AudioOutlined />} loading={preview.status === 'starting'} onClick={() => { void preview.start() }}
        aria-label="Test microphone level">Test</Button>
    </Flex>}
  </Flex>
}
