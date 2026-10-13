import { useLoaderData } from 'react-router'
import PracticeChat from '../components/chat/PracticeChat'

export default function PracticePage() {
  const session = useLoaderData()
  return <PracticeChat key={session.id} sessionId={session.id} />
}
