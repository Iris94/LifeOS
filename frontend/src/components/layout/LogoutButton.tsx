import { LogOut } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { AUTH_CONFIGURED, supabase } from '@/lib/supabase'

/**
 * Sign-out button for the Settings account section. Renders nothing while
 * auth is unconfigured (local dev, tests).
 */
export function LogoutButton() {
  const client = supabase
  if (!AUTH_CONFIGURED || !client) return null

  return (
    <Button
      type="button"
      variant="secondary"
      onClick={() => {
        void client.auth.signOut()
      }}
    >
      <LogOut aria-hidden="true" />
      Sign out
    </Button>
  )
}
