import { useCallback, useState } from 'react'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageSection } from '@/components/layout/PageSection'
import { SideScroller } from '@/components/layout/SideScroller'
import { AgentForm } from './AgentForm'
import { AgentsPanel } from './AgentsPanel'
import { useDomainsQuery, useProvidersQuery } from './api'
import { ProviderForm } from './ProviderForm'
import { ProvidersPanel } from './ProvidersPanel'
import { ThemeToggle } from './ThemeToggle'
import type { TestConnectionResult } from './schemas'

/**
 * Settings route: the add-provider and add-agent forms on top (6/6 from lg,
 * stacked below it), then agents and providers. The two lists share the row
 * on desktop (6/6), stack on tablets and sit side by side in a SideScroller
 * on phones. Everything is edited in place — no dialogs. No big page <h1>
 * either (permanent rule: the active nav item shows where the user is).
 */
export function SettingsPage() {
  const providersQuery = useProvidersQuery()
  const domainsQuery = useDomainsQuery()
  const [testResults, setTestResults] = useState<Record<string, TestConnectionResult>>({})

  const recordTest = useCallback((providerId: string, result: TestConnectionResult) => {
    setTestResults((previous) => ({ ...previous, [providerId]: result }))
  }, [])

  return (
    <PageContainer>
      <div className="flex flex-col gap-6 lg:flex-row lg:justify-between lg:gap-10">
        <ThemeToggle className="lg:order-last" />
        <div className="grid min-w-0 flex-1 grid-cols-1 gap-8 lg:grid-cols-2">
          <PageSection title="Add provider" className="min-w-0">
            <div className="mt-2 w-full">
              <ProviderForm onTested={recordTest} />
            </div>
          </PageSection>
          <PageSection title="Add agent" className="min-w-0">
            <div className="mt-2 w-full">
              <AgentForm
                providers={providersQuery.data ?? []}
                domains={domainsQuery.data ?? []}
              />
            </div>
          </PageSection>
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
    </PageContainer>
  )
}
