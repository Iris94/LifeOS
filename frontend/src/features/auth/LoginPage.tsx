import { useState, type FormEvent } from 'react'
import { DayGradient } from '@/components/background/DayGradient'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { Button } from '@/components/ui/button'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { supabase } from '@/lib/supabase'

/**
 * Single-owner sign-in. There is deliberately no sign-up form: the one
 * account is created in the Supabase dashboard (sign-up disabled there),
 * and this screen only proves identity to it.
 */
export function LoginPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (!supabase || busy) return
    setBusy(true)
    setError(null)
    const { error: signInError } = await supabase.auth.signInWithPassword({
      email: email.trim(),
      password,
    })
    setBusy(false)
    if (signInError) setError(signInError.message)
    // On success the AuthGate session listener swaps this screen for the app.
  }

  return (
    <div className="text-text relative flex min-h-dvh items-center justify-center px-4 font-sans">
      <DayGradient />
      <GlassPanel as="section" aria-label="Sign in" variant="card" className="relative z-10 w-full max-w-sm p-6">
        <h1 className="font-heading text-[17px] font-semibold tracking-[0.24em] uppercase">
          Life OS
        </h1>
        <p className="text-text-muted mt-1 text-sm">Sign in to continue.</p>

        <form onSubmit={onSubmit} className="mt-6 flex flex-col gap-4">
          <label className="field-label">
            Email
            <input
              className="field"
              type="email"
              autoComplete="email"
              required
              value={email}
              disabled={busy}
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>
          <label className="field-label">
            Password
            <input
              className="field"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              disabled={busy}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>

          {error && (
            <p role="alert" className="text-flow-expense text-sm">
              {error}
            </p>
          )}
          {busy && <CoreLoader variant="inline" size={40} label="Signing in" />}

          <Button type="submit" variant="primary" disabled={busy}>
            Sign in
          </Button>
        </form>
      </GlassPanel>
    </div>
  )
}
