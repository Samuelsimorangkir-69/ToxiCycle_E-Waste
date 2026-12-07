import { redirect } from 'next/navigation'
import { verifyServerSession } from '@/backend/auth/supabase'

export default async function HomePage() {
  const { authenticated } = await verifyServerSession()

  if (authenticated) {
    redirect('/admin')
  } else {
    redirect('/login')
  }
}

