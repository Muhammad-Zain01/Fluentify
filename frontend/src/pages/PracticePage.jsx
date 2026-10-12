import { useLoaderData, useNavigate } from 'react-router'
import { paths } from '../app/paths'
import PracticeChat from '../components/chat/PracticeChat'

export default function PracticePage() {
  const session = useLoaderData()
  const navigate = useNavigate()
  return <PracticeChat key={session.id} sessionId={session.id} onBack={() => navigate(paths.dashboard)} />
}
