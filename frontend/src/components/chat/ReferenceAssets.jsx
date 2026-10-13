import { Avatar, Image } from 'antd'

// Unmodified reference artwork, displayed as image sprites. No invented portrait
// or custom SVG waveform; replacing these with original assets is straightforward.
const source = '/reference/lesson-phrase-practice.png'

export function ReferenceAvatar({ size = 48, profile = false, robot = false, lesson = false }) {
  const objectPosition = profile ? '-1406px -14px' : robot ? '-113px -243px' : lesson ? size === 76 ? '-113px -105px' : '-127px -119px' : '-988px -618px'
  return <Avatar size={size} src={<img alt={robot ? 'Reference tutor' : lesson ? 'Lesson illustration' : 'Reference profile'} src={source} style={{ objectFit: 'none', objectPosition }} />} />
}

export function ReferenceWaveform({ right = false }) {
  return <Image preview={false} alt="" aria-hidden="true" width={right ? 248 : 196} height={48} style={{ objectFit: 'none', objectPosition: right ? '-635px -880px' : '-340px -880px' }} src={source} />
}
