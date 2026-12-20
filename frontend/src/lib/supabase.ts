import { createClient, type SupabaseClient } from '@supabase/supabase-js'

const url = import.meta.env.VITE_SUPABASE_URL ?? ''
const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY ?? ''

/**
 * Supabase Auth (single owner). When the public URL/key are not set the app
 * runs without a login gate — plain local dev and the test suite. Production
 * (Vercel env) always sets both, and the backend enforces the same tokens.
 */
export const AUTH_CONFIGURED = Boolean(url && anonKey)

export const supabase: SupabaseClient | null = AUTH_CONFIGURED
  ? createClient(url, anonKey)
  : null

/** Dispatched by the API client on a 401 so the gate drops the session. */
export const UNAUTHORIZED_EVENT = 'lifeos:unauthorized'

export function notifyUnauthorized(): void {
  window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
}

/** Current access token (supabase-js refreshes it automatically), or null. */
export async function getAccessToken(): Promise<string | null> {
  if (!supabase) return null
  const { data } = await supabase.auth.getSession()
  return data.session?.access_token ?? null
}
