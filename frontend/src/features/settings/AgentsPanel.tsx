import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { useAgentsQuery, useProvidersQuery, useUpdateAgentMutation } from './api'
import type { Agent, Provider } from './schemas'

function AgentCard({ agent, providers }: { agent: Agent; providers: Provider[] }) {
  const updateMutation = useUpdateAgentMutation()
  const [modelOverride, setModelOverride] = useState(agent.model_override ?? '')
  const modelChanged = modelOverride.trim() !== (agent.model_override ?? '')

  return (
    <GlassPanel variant="card" className="flex h-full flex-col gap-3" padding="sm">
      <div className="flex items-baseline justify-between gap-2">
        <p className="truncate font-medium text-(--text)">{agent.name}</p>
        <p className="shrink-0 font-mono text-[11px] text-(--text-muted)">{agent.slug}</p>
      </div>
      <p className="truncate font-mono text-[11px] text-(--text-muted)" title={agent.md_spec_path}>
        {agent.md_spec_path} • {agent.role}
      </p>

      <label className="flex flex-col gap-1.5 text-[13px] font-medium text-(--text)">
        Provider
        <select
          value={agent.provider_id ?? ''}
          disabled={updateMutation.isPending}
          onChange={(event) =>
            updateMutation.mutate({
              slug: agent.slug,
              body: { provider_id: event.target.value || null },
            })
          }
          className="h-10 w-full rounded-none border-0 border-b border-(--edge) bg-(--field) px-3 text-sm text-(--text) outline-none focus-visible:border-b-2 focus-visible:border-(--gold)"
        >
          <option value="">No provider assigned</option>
          {providers.map((provider) => (
            <option key={provider.id} value={provider.id}>
              {provider.name} — {provider.default_model}
            </option>
          ))}
        </select>
      </label>

      <label className="flex flex-col gap-1.5 text-[13px] font-medium text-(--text)">
        Model override (optional)
        <Input
          value={modelOverride}
          onChange={(event) => setModelOverride(event.target.value)}
          placeholder={providers.find((p) => p.id === agent.provider_id)?.default_model ?? ''}
          autoComplete="off"
        />
      </label>

      {updateMutation.isError && (
        <p role="alert" className="text-sm text-(--gold-text)">
          Could not save ({updateMutation.error.message}).
        </p>
      )}

      <div className="mt-auto">
        <Button
          type="button"
          disabled={updateMutation.isPending || !modelChanged}
          onClick={() =>
            updateMutation.mutate({
              slug: agent.slug,
              body: { model_override: modelOverride.trim() || null },
            })
          }
        >
          {updateMutation.isPending ? 'Saving…' : 'Save'}
        </Button>
      </div>
    </GlassPanel>
  )
}

export function AgentsPanel() {
  const agentsQuery = useAgentsQuery()
  const providersQuery = useProvidersQuery()

  return (
    <section aria-label="Agents" className="mt-8">
      <h2 className="section-label">
        AGENTS
      </h2>

      {agentsQuery.isPending || providersQuery.isPending ? (
        <div className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-busy="true">
          <Skeleton className="h-[210px] w-full bg-(--secondary)" />
          <Skeleton className="h-[210px] w-full bg-(--secondary)" />
        </div>
      ) : agentsQuery.isError || providersQuery.isError ? (
        <p role="alert" className="mt-3 text-sm text-(--gold-text)">
          Could not load agents. Is the backend running?
        </p>
      ) : agentsQuery.data.length === 0 ? (
        <p className="mt-3 text-sm text-(--text-muted)">
          No agents yet. Run <span className="font-mono">python -m app.seed</span> in backend/.
        </p>
      ) : (
        <div className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {agentsQuery.data.map((agent) => (
            <AgentCard
              key={`${agent.id}-${agent.updated_at}`}
              agent={agent}
              providers={providersQuery.data ?? []}
            />
          ))}
        </div>
      )}
    </section>
  )
}
