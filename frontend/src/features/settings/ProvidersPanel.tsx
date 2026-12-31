import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { Pencil, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { Skeleton } from '@/components/ui/skeleton'
import { PageSection } from '@/components/layout/PageSection'
import { Card } from '@/components/widgets/Card'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import {
  failedTest,
  useDeleteProviderMutation,
  useProvidersQuery,
  useTestProviderMutation,
} from './api'
import { PROVIDER_GRID_CLASS } from './card-grid'
import { ProviderForm } from './ProviderForm'
import { apiPost } from '@/lib/api-client'
import {
  providerBalanceSchema,
  type Provider,
  type ProviderBalance,
  type TestConnectionResult,
} from './schemas'
import { InlineError } from '@/components/feedback/InlineError'

interface ProvidersPanelProps {
  testResults: Record<string, TestConnectionResult>
  onTested: (providerId: string, result: TestConnectionResult) => void
}

/** Saved AI providers as cards; testing happens on the card, editing in the Modal. */
export function ProvidersPanel({ testResults, onTested }: ProvidersPanelProps) {
  const providersQuery = useProvidersQuery()
  const deleteMutation = useDeleteProviderMutation()
  const testMutation = useTestProviderMutation()
  const [balances, setBalances] = useState<Record<string, ProviderBalance>>({})
  const balanceMutation = useMutation({
    mutationFn: (id: string) => apiPost(`/api/providers/${id}/balance`, {}, providerBalanceSchema),
    onSuccess: (data, id) => setBalances((current) => ({ ...current, [id]: data })),
  })
  const [editingProvider, setEditingProvider] = useState<Provider | null>(null)
  const [editDirty, setEditDirty] = useState(false)
  const [editPending, setEditPending] = useState(false)
  const [editValid, setEditValid] = useState(false)

  const openEdit = (provider: Provider) => {
    setEditDirty(false)
    setEditPending(false)
    setEditValid(false)
    setEditingProvider(provider)
  }
  const closeEdit = () => {
    setEditingProvider(null)
    setEditDirty(false)
    setEditPending(false)
    setEditValid(false)
  }

  return (
    <>
      <PageSection title="AI providers">
        {deleteMutation.isError && (
          <InlineError className="mt-3">
            Could not delete the provider ({deleteMutation.error.message}). It may still be assigned
            to an agent.
          </InlineError>
        )}

        {providersQuery.isPending ? (
          <div className={PROVIDER_GRID_CLASS} aria-busy="true">
            {[0, 1, 2, 3].map((index) => (
              <Skeleton key={index} className="bg-secondary h-[150px] w-full" />
            ))}
          </div>
        ) : providersQuery.isError ? (
          <p className="text-gold-text mt-3 text-sm">
            Could not load providers ({providersQuery.error.message}). Is the backend running?
          </p>
        ) : providersQuery.data.length === 0 ? (
          <p className="text-text-muted mt-3 text-sm">
            No providers yet. Add your first one above.
          </p>
        ) : (
          <div className={PROVIDER_GRID_CLASS}>
            {providersQuery.data.map((provider) => {
              const result = testResults[provider.id]
              const balance = balances[provider.id]
              const testingThis = testMutation.isPending && testMutation.variables === provider.id
              const balancingThis =
                balanceMutation.isPending && balanceMutation.variables === provider.id
              return (
                <Card
                  key={provider.id}
                  title={
                    <>
                      {provider.name}
                      {!provider.is_active && <span className="text-text-muted"> (inactive)</span>}
                    </>
                  }
                  className="gap-2"
                  busyLabel={
                    testingThis
                      ? 'Establishing connection'
                      : balancingThis
                        ? 'Checking balance'
                        : undefined
                  }
                >
                  <div className="min-w-0">
                    <p className="text-text-muted truncate font-mono text-xs">
                      {provider.default_model}
                    </p>
                    <p className="text-text-muted truncate font-mono text-[11px]">
                      {provider.base_url}
                    </p>
                    <p className="text-text-muted mt-1 font-mono text-xs">
                      <span className="sr-only">API key:</span>••••••••
                    </p>
                    {provider.runs_30d > 0 && (
                      <p className="text-text-muted mt-1 font-mono text-[11px]">
                        30d: {provider.tokens_30d_in.toLocaleString()} in ·{' '}
                        {provider.tokens_30d_out.toLocaleString()} out · {provider.runs_30d} runs
                      </p>
                    )}
                  </div>

                  <div className="mt-auto flex flex-wrap items-center gap-2 pt-1">
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      className="min-w-0 flex-1"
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
                      variant="secondary"
                      size="sm"
                      className="min-w-0 flex-1"
                      disabled={balanceMutation.isPending}
                      onClick={() => balanceMutation.mutate(provider.id)}
                    >
                      Balance
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      className="action-edit -mr-2 shrink-0"
                      aria-label={`Edit ${provider.name}`}
                      onClick={() => openEdit(provider)}
                    >
                      <Pencil />
                    </Button>
                    <ConfirmButton
                      variant="ghost"
                      size="icon"
                      className="action-delete shrink-0"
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
                      <p className="text-gold-text text-xs">Connected in {result.latency_ms}ms</p>
                    ) : (
                      <p className="text-gold-text text-xs break-words">Failed: {result.error}</p>
                    ))}
                  {balance &&
                    (balance.error ? (
                      <p className="text-gold-text text-xs break-words">
                        Balance failed: {balance.error}
                      </p>
                    ) : balance.supported ? (
                      <p className="text-gold-text text-xs break-words">
                        {balance.balances
                          .map(
                            (row) =>
                              `${row.currency}: ${row.total_balance} total (${row.granted_balance} granted · ${row.topped_up_balance} topped up)`,
                          )
                          .join('; ') || 'No balance reported'}
                      </p>
                    ) : (
                      <p className="text-text-muted text-xs">Provider does not report a balance</p>
                    ))}
                </Card>
              )
            })}
          </div>
        )}
      </PageSection>

      <Modal
        open={editingProvider !== null}
        onOpenChange={(open) => {
          if (!open) closeEdit()
        }}
        title={editingProvider ? `Edit ${editingProvider.name}` : ''}
        dirty={editDirty}
        busy={editPending}
        footer={
          editingProvider && (
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={closeEdit}>
                Cancel
              </Button>
              <Button type="submit" form="provider-form" variant="primary" disabled={!editValid}>
                Save
              </Button>
            </div>
          )
        }
      >
        {editingProvider && (
          <ProviderForm
            key={editingProvider.id}
            provider={editingProvider}
            onTested={onTested}
            onClose={closeEdit}
            onDirtyChange={setEditDirty}
            onPendingChange={setEditPending}
            onValidityChange={setEditValid}
          />
        )}
      </Modal>
    </>
  )
}
