import { verifyServerSession } from '@/backend/auth/supabase'
import LandingPage from '@/frontend/components/LandingPage'

export default async function HomePage() {
  const { authenticated } = await verifyServerSession()

  return <LandingPage isAuthenticated={authenticated} />
}
