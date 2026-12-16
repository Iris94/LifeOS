import { useState } from 'react'
import { Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { useDeleteProviderMutation, useProvidersQuery, useTestProviderMutation } from './api'
import type { TestConnectionResult } from './schemas'

const GRID_CLASS = 'grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4'

export function ProvidersPanel() {
  const providersQuery = useProvidersQuery()
  const deleteMutation = useDeleteProviderMutation()
  const testMutation = useTestProviderMutation()
  const [testResults, setTestResults] = useState<Record<string, TestConnectionResult>>({})

  return (
    <div className="mt-4">
      {deleteMutation.isError && (
        <p role="alert" className="mb-3 text-sm text-(--gold-text)">
          Could not delete the provider ({deleteMutation.error.message}). It may still be assigned
          to an agent.
        </p>
      )}

      {providersQuery.isPending ? (
        <div className={GRID_CLASS} aria-busy="true">
          {[0, 1, 2, 3].map((index) => (
            <Skeleton key={index} className="h-[150px] w-full bg-(--secondary)" />
          ))}
        </div>
      ) : providersQuery.isError ? (
        <p className="text-sm text-(--gold-text)">
          Could not load providers ({providersQuery.error.message}). Is the backend running?
        </p>
      ) : providersQuery.data.length === 0 ? (
        <p className="text-sm text-(--text-muted)">
          No providers yet. Use Add provider above to add your first one.
        </p>
      ) : (
        <div className={GRID_CLASS}>
          {providersQuery.data.map((provider) => {
            const result = testResults[provider.id]
            const testingThis = testMutation.isPending && testMutation.variables === provider.id
            return (
              <GlassPanel
                key={provider.id}
                variant="card"
                className="flex h-full flex-col gap-2"
                padding="sm"
              >
                <div className="min-w-0">
                  <p className="truncate font-medium text-(--text)">
                    {provider.name}
                    {!provider.is_active && (
                      <span className="text-(--text-muted)"> (inactive)</span>
                    )}
                  </p>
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
                        onSuccess: (data) =>
                          setTestResults((prev) => ({ ...prev, [provider.id]: data })),
                      })
                    }
                  >
                    {testingThis ? 'Testing…' : 'Test'}
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    className="shrink-0"
                    aria-label={`Delete ${provider.name}`}
                    disabled={deleteMutation.isPending}
                    onClick={() => deleteMutation.mutate(provider.id)}
                  >
                    <Trash2 />
                  </Button>
                </div>

                {result &&
                  (result.ok ? (
                    <p className="text-xs text-(--gold-text)">Connected in {result.latency_ms}ms</p>
                  ) : (
                    <p className="text-xs text-(--gold-text)">Failed: {result.error}</p>
                  ))}
              </GlassPanel>
            )
          })}
        </div>
      )}
    </div>
  )
}
