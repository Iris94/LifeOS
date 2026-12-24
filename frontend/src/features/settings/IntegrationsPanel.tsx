import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { z } from 'zod'

import { InlineError } from '@/components/feedback/InlineError'
import { PageSection } from '@/components/layout/PageSection'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Card } from '@/components/widgets/Card'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { apiDelete, apiGet, apiPost, apiPut } from '@/lib/api-client'

const integrationSchema = z.object({
  kind: z.string(),
  label: z.string(),
  secret_label: z.string(),
  help: z.string(),
  connected: z.boolean(),
  status: z.enum(['untested', 'ok', 'error']),
  last_error: z.string(),
  used_today: z.number().nullable().default(null),
  daily_limit: z.number().nullable().default(null),
  limit_unit: z.string().default('searches'),
})
type Integration = z.infer<typeof integrationSchema>
const testSchema = z.object({ ok: z.boolean(), detail: z.string() })

function IntegrationCard({ integration }: { integration: Integration }) {
  const queryClient = useQueryClient()
  const [secret, setSecret] = useState('')
  const path = `/api/integrations/${integration.kind}`
  // Also refreshes the repository list a project chooses from.
  const onSettled = () => queryClient.invalidateQueries({ queryKey: ['integrations'] })
  const test = useMutation({ mutationFn: () => apiPost(`${path}/test`, {}, testSchema), onSettled })
  const save = useMutation({
    mutationFn: () => apiPut(path, { secret: secret.trim() }),
    onSuccess: () => {
      setSecret('')
      test.mutate()
    },
    onSettled,
  })
  const remove = useMutation({
    mutationFn: () => apiDelete(path),
    onSuccess: () => test.reset(),
    onSettled,
  })
  const error = save.error ?? test.error ?? remove.error

  const state = test.data?.ok
    ? test.data.detail
    : integration.status === 'error'
      ? `Failed: ${integration.last_error}`
      : integration.status === 'ok'
        ? 'Works'
        : 'Not tested yet'

  return (
    <Card
      title={integration.label}
      busyLabel={save.isPending ? 'Saving' : test.isPending ? 'Establishing connection' : undefined}
    >
      <p className="text-text-muted text-xs">{integration.help}</p>
      {integration.daily_limit != null && (
        <p className="text-text-muted text-xs">
          Used today: {integration.used_today ?? 0} / {integration.daily_limit}{' '}
          {integration.limit_unit}
        </p>
      )}
      <form
        className="mt-auto flex flex-col gap-3"
        onSubmit={(event: FormEvent) => {
          event.preventDefault()
          if (secret.trim().length >= 8) save.mutate()
        }}
      >
        <label className="field-label">
          {integration.secret_label}
          {integration.connected && ' (saved, enter a new one to replace it)'}
          <Input
            type="password"
            autoComplete="new-password"
            spellCheck={false}
            value={secret}
            onChange={(event) => setSecret(event.target.value)}
          />
        </label>
        <div className="flex items-center gap-2">
          <Button
            type="submit"
            variant="secondary"
            size="sm"
            className="flex-1"
            disabled={secret.trim().length < 8}
          >
            {integration.connected ? 'Replace' : 'Connect'}
          </Button>
          {integration.connected && (
            <>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                className="flex-1"
                onClick={() => test.mutate()}
              >
                Test connection
              </Button>
              <ConfirmButton
                variant="ghost"
                size="icon"
                className="action-delete shrink-0"
                aria-label={`Disconnect ${integration.label}`}
                confirmLabel="Disconnect?"
                disabled={remove.isPending}
                onConfirm={() => remove.mutate()}
              >
                <Trash2 />
              </ConfirmButton>
            </>
          )}
        </div>
      </form>
      {integration.connected && (
        <p role="status" className="text-gold-text text-xs break-words">
          {state}
        </p>
      )}
      {error && <InlineError>Could not do this ({error.message}).</InlineError>}
    </Card>
  )
}

/** Outside services with one secret each. The secret is encrypted on the
 * server and never comes back, so a connected card only says that it is. */
export function IntegrationsPanel() {
  const query = useQuery({
    queryKey: ['integrations', 'list'],
    queryFn: ({ signal }) => apiGet('/api/integrations', z.array(integrationSchema), signal),
    staleTime: 60_000,
  })
  return (
    <PageSection title="Integrations">
      {query.isError ? (
        <InlineError>Could not load integrations ({query.error.message}).</InlineError>
      ) : (
        <div className="button-card-grid mt-3" aria-busy={query.isPending}>
          {query.isPending ? (
            <Skeleton className="bg-secondary h-44 w-full" />
          ) : (
            query.data.map((row) => <IntegrationCard key={row.kind} integration={row} />)
          )}
        </div>
      )}
    </PageSection>
  )
}
