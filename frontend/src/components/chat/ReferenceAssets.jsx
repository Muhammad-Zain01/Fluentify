import { Avatar } from 'antd'

// Unmodified reference portrait artwork, displayed as image sprites.
const source = '/reference/lesson-phrase-practice.png'

export function ReferenceAvatar({ size = 48, profile = false, robot = false, lesson = false }) {
  const objectPosition = profile ? '-1406px -14px' : robot ? '-113px -243px' : lesson ? size === 76 ? '-113px -105px' : '-127px -119px' : '-988px -618px'
  return <Avatar size={size} style={{ flexShrink: 0 }} src={<img alt={robot ? 'Reference tutor' : lesson ? 'Lesson illustration' : 'Reference profile'} src={source} style={{ objectFit: 'none', objectPosition }} />} />
}
