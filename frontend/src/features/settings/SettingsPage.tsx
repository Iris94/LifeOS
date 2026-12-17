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
      <div className="flex flex-col gap-6 lg:flex-row lg:justify-between lg:gap-10">
        <ThemeToggle className="lg:order-last" />
        <div className="grid min-w-0 flex-1 grid-cols-1 gap-4 sm:grid-cols-2">
          <AddCardButton
            title="Add provider"
            className="min-h-36"
            onClick={() => openAdd('provider')}
          />
          <AddCardButton title="Add agent" className="min-h-36" onClick={() => openAdd('agent')} />
        </div>
      </div>

      <hr className="rule-fade my-8" />

      <SideScroller
        label="Agents and AI providers"
        className="md:grid md:grid-cols-12 md:gap-x-8 md:gap-y-8"
      >
        <div className="w-[88%] shrink-0 snap-start md:col-span-12 md:w-auto lg:col-span-6">
          <AgentsPanel />
        </div>
        <div className="w-[88%] shrink-0 snap-start md:col-span-12 md:w-auto lg:col-span-6">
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
