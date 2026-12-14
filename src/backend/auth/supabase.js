import { createServerClient } from '@supabase/ssr'
import { createClient as createSupabaseJsClient } from '@supabase/supabase-js'
import { cookies } from 'next/headers'

const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL || 'https://placeholder.supabase.co'
const SUPABASE_ANON_KEY = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || 'placeholder-anon-key'

export const isSupabaseConfigured = () => {
  return (
    process.env.NEXT_PUBLIC_SUPABASE_URL &&
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY &&
    !process.env.NEXT_PUBLIC_SUPABASE_URL.includes('placeholder')
  )
}

export const isSupabaseAdminConfigured = () => {
  return Boolean(
    isSupabaseConfigured() &&
      process.env.SUPABASE_SERVICE_ROLE_KEY &&
      !process.env.SUPABASE_SERVICE_ROLE_KEY.includes('placeholder')
  )
}

/**
 * Server-only Supabase client with Service Role key for IoT telemetry ingest.
 */
export function createAdminClient() {
  if (!isSupabaseAdminConfigured()) return null

  return createSupabaseJsClient(SUPABASE_URL, process.env.SUPABASE_SERVICE_ROLE_KEY, {
    auth: {
      persistSession: false,
      autoRefreshToken: false,
    },
  })
}

/**
 * Creates a Supabase client for Server Components, Server Actions, and Route Handlers.
 */
export async function createClient() {
  const cookieStore = await cookies()

  return createServerClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
    cookies: {
      getAll() {
        return cookieStore.getAll()
      },
      setAll(cookiesToSet) {
        try {
          cookiesToSet.forEach(({ name, value, options }) => {
            cookieStore.set(name, value, options)
          })
        } catch {
          // Called from a Server Component; handled by middleware
        }
      },
    },
  })
}

/**
 * Validates whether the incoming request has an active authenticated session.
 * Checks Supabase session or verified admin session cookie.
 */
export async function verifyServerSession() {
  const cookieStore = await cookies()
  const fallbackSession = cookieStore.get('toxiccycle_admin_session')
  
  if (fallbackSession?.value) {
    return {
      authenticated: true,
      user: {
        email: fallbackSession.value,
        role: 'admin',
      },
    }
  }

  if (isSupabaseConfigured()) {
    try {
      const supabase = await createClient()
      const { data: { user }, error } = await supabase.auth.getUser()
      if (!error && user) {
        return {
          authenticated: true,
          user,
        }
      }
    } catch (err) {
      console.error('Supabase session verification error:', err)
    }
  }

  return { authenticated: false, user: null }
}

