import { useEffect, useState, type ReactNode } from 'react'
import { DayGradient } from '@/components/background/DayGradient'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { AUTH_CONFIGURED, UNAUTHORIZED_EVENT, supabase } from '@/lib/supabase'
import { LoginPage } from './LoginPage'

/**
 * Holds the app behind the Supabase session: children render only with a
 * signed-in owner. Unconfigured (no public Supabase env) it is transparent,
 * which is the local-dev and test path. A 401 from the API drops the
 * session here and returns to the login screen.
 */
export function AuthGate({ children }: { children: ReactNode }) {
  const [signedIn, setSignedIn] = useState<boolean | null>(
    AUTH_CONFIGURED ? null : true,
  )

  useEffect(() => {
    const client = supabase
    if (!client) return

    const {
      data: { subscription },
    } = client.auth.onAuthStateChange((_event, session) => {
      setSignedIn(session !== null)
    })

    const onUnauthorized = () => {
      void client.auth.signOut()
    }
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    return () => {
      subscription.unsubscribe()
      window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    }
  }, [])

  if (!AUTH_CONFIGURED || signedIn) return <>{children}</>

  if (signedIn === null) {
    return (
      <div className="text-text relative flex min-h-dvh items-center justify-center font-sans">
        <DayGradient />
        <CoreLoader variant="inline" size={56} label="Checking your session" />
      </div>
    )
  }

  return <LoginPage />
}
