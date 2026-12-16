import { useState } from 'react'
import { Pencil, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { PageSection } from '@/components/layout/PageSection'
import { Card } from '@/components/widgets/Card'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { cn } from '@/lib/utils'
import {
  failedTest,
  useDeleteProviderMutation,
  useProvidersQuery,
  useTestProviderMutation,
} from './api'
import { PROVIDER_GRID_CLASS } from './card-grid'
import { ProviderForm } from './ProviderForm'
import type { TestConnectionResult } from './schemas'

interface ProvidersPanelProps {
  testResults: Record<string, TestConnectionResult>
  onTested: (providerId: string, result: TestConnectionResult) => void
}

/** Saved AI providers as cards; testing and editing happen inside the card. */
export function ProvidersPanel({ testResults, onTested }: ProvidersPanelProps) {
  const providersQuery = useProvidersQuery()
  const deleteMutation = useDeleteProviderMutation()
  const testMutation = useTestProviderMutation()
  const [editingId, setEditingId] = useState<string | null>(null)

  return (
    <PageSection title="AI providers">

      {deleteMutation.isError && (
        <p role="alert" className="mt-3 text-sm text-(--gold-text)">
          Could not delete the provider ({deleteMutation.error.message}). It may still be assigned
          to an agent.
        </p>
      )}

      {providersQuery.isPending ? (
        <div className={PROVIDER_GRID_CLASS} aria-busy="true">
          {[0, 1, 2, 3].map((index) => (
            <Skeleton key={index} className="h-[150px] w-full bg-(--secondary)" />
          ))}
        </div>
      ) : providersQuery.isError ? (
        <p className="mt-3 text-sm text-(--gold-text)">
          Could not load providers ({providersQuery.error.message}). Is the backend running?
        </p>
      ) : providersQuery.data.length === 0 ? (
        <p className="mt-3 text-sm text-(--text-muted)">
          No providers yet. Add your first one above.
        </p>
      ) : (
        <div className={cn(PROVIDER_GRID_CLASS, editingId && 'items-start')}>
          {providersQuery.data.map((provider) => {
            const result = testResults[provider.id]
            const testingThis = testMutation.isPending && testMutation.variables === provider.id
            if (provider.id === editingId) {
              return (
                <GlassPanel key={provider.id} variant="card" padding="md">
                  <ProviderForm
                    provider={provider}
                    onTested={onTested}
                    onClose={() => setEditingId(null)}
                  />
                </GlassPanel>
              )
            }
            return (
              <Card
                key={provider.id}
                title={
                  <>
                    {provider.name}
                    {!provider.is_active && (
                      <span className="text-(--text-muted)"> (inactive)</span>
                    )}
                  </>
                }
                className="gap-2"
                busyLabel={testingThis ? 'Establishing connection' : undefined}
              >
                <div className="min-w-0">
                  <p className="truncate font-mono text-xs text-(--text-muted)">
                    {provider.default_model}
                  </p>
                  <p className="truncate font-mono text-[11px] text-(--text-muted)">
                    {provider.base_url}
                  </p>
                  <p className="mt-1 font-mono text-xs text-(--text-muted)">
                    <span className="sr-only">API key:</span>••••••••
                  </p>
                </div>

                <div className="mt-auto flex items-center gap-2 pt-1">
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    className="flex-1"
                    disabled={testMutation.isPending}
                    onClick={() =>
                      testMutation.mutate(provider.id, {
                        onSuccess: (data) => onTested(provider.id, data),
                        onError: (error) => onTested(provider.id, failedTest(provider.id, error)),
                      })
                    }
                  >
                    Test
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    className="-mr-2 shrink-0"
                    aria-label={`Edit ${provider.name}`}
                    onClick={() => setEditingId(provider.id)}
                  >
                    <Pencil />
                  </Button>
                  <ConfirmButton
                    variant="ghost"
                    size="icon"
                    className="shrink-0"
                    aria-label={`Delete ${provider.name}`}
                    confirmLabel="Delete provider?"
                    disabled={deleteMutation.isPending}
                    onConfirm={() => deleteMutation.mutate(provider.id)}
                  >
                    <Trash2 />
                  </ConfirmButton>
                </div>

                {result &&
                  (result.ok ? (
                    <p className="text-xs text-(--gold-text)">Connected in {result.latency_ms}ms</p>
                  ) : (
                    <p className="text-xs break-words text-(--gold-text)">Failed: {result.error}</p>
                  ))}

              </Card>
            )
          })}
        </div>
      )}
    </PageSection>
  )
}
