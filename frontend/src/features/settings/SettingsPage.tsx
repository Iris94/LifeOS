import { useCallback, useEffect, useState } from 'react'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { LogoutButton } from '@/components/layout/LogoutButton'
import { PageContainer } from '@/components/layout/PageContainer'
import { SideScroller } from '@/components/layout/SideScroller'
import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { AddCardButton } from '@/components/widgets/AddCardButton'
import { AUTH_CONFIGURED, supabase } from '@/lib/supabase'
import { AgentForm } from './AgentForm'
import { AgentsPanel } from './AgentsPanel'
import { useDomainsQuery, useProvidersQuery } from './api'
import { ImportForm } from './ImportForm'
import { IntegrationsPanel } from './IntegrationsPanel'
import { ProviderForm } from './ProviderForm'
import { ProvidersPanel } from './ProvidersPanel'
import { ThemeToggle } from './ThemeToggle'
import type { TestConnectionResult } from './schemas'

type AddKind = 'provider' | 'agent' | 'import' | null

/**
 * Settings route: two AddCardButton cards on top (Add provider, Add agent)
 * with the theme switcher beside them, then agents and providers. Adding
 * (and editing, in the panels) happens in the one Modal — the same logic
 * as creating a workout — never inline and never in a popup of its own.
 * No big page <h1> either (permanent rule: the active nav item shows
 * where the user is).
 */
export function SettingsPage() {
  const providersQuery = useProvidersQuery()
  const domainsQuery = useDomainsQuery()
  const [testResults, setTestResults] = useState<Record<string, TestConnectionResult>>({})
  const [adding, setAdding] = useState<AddKind>(null)
  const [addDirty, setAddDirty] = useState(false)
  const [addPending, setAddPending] = useState(false)
  const [addValid, setAddValid] = useState(false)
  const [accountEmail, setAccountEmail] = useState<string | null>(null)

  useEffect(() => {
    if (!supabase) return
    let cancelled = false
    void supabase.auth.getUser().then(({ data }) => {
      if (!cancelled) setAccountEmail(data.user?.email ?? null)
    })
    return () => {
      cancelled = true
    }
  }, [])

  const recordTest = useCallback((providerId: string, result: TestConnectionResult) => {
    setTestResults((previous) => ({ ...previous, [providerId]: result }))
  }, [])

  const openAdd = (kind: Exclude<AddKind, null>) => {
    setAddDirty(false)
    setAddPending(false)
    setAddValid(false)
    setAdding(kind)
  }
  const closeAdd = () => {
    setAdding(null)
    setAddDirty(false)
    setAddPending(false)
    setAddValid(false)
  }

  return (
    <PageContainer>
      <div className="button-card-grid">
        <ThemeToggle className="laptop:order-last laptop:justify-self-end desktop:col-start-4" />
        <AddCardButton title="Add provider" onClick={() => openAdd('provider')} />
        <AddCardButton title="Add agent" onClick={() => openAdd('agent')} />
        <AddCardButton title="Import conversation" onClick={() => openAdd('import')} />
      </div>

      <hr className="rule-fade my-8" />

      <SideScroller
        label="Agents and AI providers"
        className="laptop:grid laptop:grid-cols-12 laptop:gap-x-8 laptop:gap-y-8"
      >
        <div className="laptop:col-span-6 laptop:w-auto w-[88%] shrink-0 snap-start">
          <AgentsPanel />
        </div>
        <div className="laptop:col-span-6 laptop:w-auto w-[88%] shrink-0 snap-start">
          <ProvidersPanel testResults={testResults} onTested={recordTest} />
        </div>
      </SideScroller>

      <hr className="rule-fade my-8" />
      <IntegrationsPanel />

      {AUTH_CONFIGURED && (
        <>
          <hr className="rule-fade my-8" />
          <div className="flex items-center justify-between gap-4">
            <div className="min-w-0">
              <p className="section-label">Account</p>
              {accountEmail && (
                <p className="text-text-muted mt-1 truncate text-sm">{accountEmail}</p>
              )}
            </div>
            <LogoutButton />
          </div>
        </>
      )}

      <Modal
        open={adding === 'provider'}
        onOpenChange={(open) => {
          if (!open) closeAdd()
        }}
        title="Add provider"
        dirty={addDirty}
        busy={addPending}
        footer={
          adding === 'provider' && (
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={closeAdd}>
                Cancel
              </Button>
              <Button type="submit" form="provider-form" variant="primary" disabled={!addValid}>
                Add provider
              </Button>
            </div>
          )
        }
      >
        {adding === 'provider' && (
          <ProviderForm
            onTested={recordTest}
            onClose={closeAdd}
            onDirtyChange={setAddDirty}
            onPendingChange={setAddPending}
            onValidityChange={setAddValid}
          />
        )}
      </Modal>

      <Modal
        open={adding === 'agent'}
        onOpenChange={(open) => {
          if (!open) closeAdd()
        }}
        title="Add agent"
        size="wide"
        dirty={addDirty}
        busy={addPending}
        footer={
          adding === 'agent' && (
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={closeAdd}>
                Cancel
              </Button>
              <Button type="submit" form="agent-form" variant="primary" disabled={!addValid}>
                Add agent
              </Button>
            </div>
          )
        }
      >
        {adding === 'agent' && (
          <AgentForm
            providers={providersQuery.data ?? []}
            domains={domainsQuery.data ?? []}
            onClose={closeAdd}
            onDirtyChange={setAddDirty}
            onPendingChange={setAddPending}
            onValidityChange={setAddValid}
          />
        )}
      </Modal>

      <Modal
        open={adding === 'import'}
        onOpenChange={(open) => {
          if (!open) closeAdd()
        }}
        title="Import conversation"
        dirty={addDirty}
        busy={addPending}
        footer={
          adding === 'import' && (
            <div className="flex items-center justify-end gap-2">
              {addPending && (
                <CoreLoader variant="inline" size={28} label="Importing…" className="mr-auto" />
              )}
              <Button type="button" variant="secondary" onClick={closeAdd}>
                Close
              </Button>
              <Button type="submit" form="import-form" variant="primary" disabled={!addValid}>
                Import
              </Button>
            </div>
          )
        }
      >
        {adding === 'import' && (
          <ImportForm
            onDirtyChange={setAddDirty}
            onPendingChange={setAddPending}
            onValidityChange={setAddValid}
          />
        )}
      </Modal>
    </PageContainer>
  )
}
