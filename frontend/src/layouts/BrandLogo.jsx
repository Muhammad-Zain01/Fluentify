import { siteName } from '../app/pageMeta'

// The full logo when there is room, the mascot alone in a collapsed sidebar.
export default function BrandLogo({ collapsed, height }) {
  return <img className="brand-logo" src={collapsed ? '/favicon.svg' : '/logo.svg'} alt={siteName} height={height} />
}
