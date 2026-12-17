import { useCallback, useState } from 'react'
import { PageContainer } from '@/components/layout/PageContainer'
import { SideScroller } from '@/components/layout/SideScroller'
import { Modal } from '@/components/ui/modal'
import { AddCardButton } from '@/components/widgets/AddCardButton'
import { AgentForm } from './AgentForm'
import { AgentsPanel } from './AgentsPanel'
import { useDomainsQuery, useProvidersQuery } from './api'
import { ProviderForm } from './ProviderForm'
import { ProvidersPanel } from './ProvidersPanel'
import { ThemeToggle } from './ThemeToggle'
import type { TestConnectionResult } from './schemas'

type AddKind = 'provider' | 'agent' | null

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

  const recordTest = useCallback((providerId: string, result: TestConnectionResult) => {
    setTestResults((previous) => ({ ...previous, [providerId]: result }))
  }, [])

  const openAdd = (kind: Exclude<AddKind, null>) => {
    setAddDirty(false)
    setAddPending(false)
    setAdding(kind)
  }
  const closeAdd = () => {
    setAdding(null)
    setAddDirty(false)
    setAddPending(false)
  }

  return (
    <PageContainer>
      <div className="button-card-grid">
        <ThemeToggle className="laptop:order-last laptop:justify-self-end desktop:col-start-4" />
        <AddCardButton title="Add provider" onClick={() => openAdd('provider')} />
        <AddCardButton title="Add agent" onClick={() => openAdd('agent')} />
      </div>

      <hr className="rule-fade my-8" />

      <SideScroller
        label="Agents and AI providers"
        className="laptop:grid laptop:grid-cols-12 laptop:gap-x-8 laptop:gap-y-8"
      >
        <div className="w-[88%] shrink-0 snap-start laptop:col-span-6 laptop:w-auto">
          <AgentsPanel />
        </div>
        <div className="w-[88%] shrink-0 snap-start laptop:col-span-6 laptop:w-auto">
          <ProvidersPanel testResults={testResults} onTested={recordTest} />
        </div>
      </SideScroller>

      <Modal
        open={adding === 'provider'}
        onOpenChange={(open) => {
          if (!open) closeAdd()
        }}
        title="Add provider"
        dirty={addDirty}
        busy={addPending}
      >
        {adding === 'provider' && (
          <ProviderForm
            onTested={recordTest}
            onClose={closeAdd}
            onDirtyChange={setAddDirty}
            onPendingChange={setAddPending}
          />
        )}
      </Modal>

      <Modal
        open={adding === 'agent'}
        onOpenChange={(open) => {
          if (!open) closeAdd()
        }}
        title="Add agent"
        dirty={addDirty}
        busy={addPending}
      >
        {adding === 'agent' && (
          <AgentForm
            providers={providersQuery.data ?? []}
            domains={domainsQuery.data ?? []}
            onClose={closeAdd}
            onDirtyChange={setAddDirty}
            onPendingChange={setAddPending}
          />
        )}
      </Modal>
    </PageContainer>
  )
}
