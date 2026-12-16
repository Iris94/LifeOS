import { useState } from 'react'
import { Pencil, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { PageSection } from '@/components/layout/PageSection'
import { Card } from '@/components/widgets/Card'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import { AGENT_GRID_CLASS } from './card-grid'
import {
  useAgentsQuery,
  useDeleteAgentMutation,
  useDomainsQuery,
  useProvidersQuery,
} from './api'
import { AgentForm } from './AgentForm'
import type { Agent, DomainOption, Provider } from './schemas'

function isNeuro(agent: Agent): boolean {
  return agent.role === 'orchestrator' || agent.slug === 'neuro'
}

interface AgentCardProps {
  agent: Agent
  providers: Provider[]
  domains: DomainOption[]
  deletePending: boolean
  onDelete: (slug: string) => void
  onEdit: (slug: string) => void
}

function AgentCard({ agent, providers, domains, deletePending, onDelete, onEdit }: AgentCardProps) {
  const provider = providers.find((entry) => entry.id === agent.provider_id)
  const domainLabel =
    agent.domain !== null
      ? (domains.find((entry) => entry.key === agent.domain)?.label ?? agent.domain)
      : null

  return (
    <Card
      title={agent.name}
      badge={
        <span className="flex shrink-0 items-center gap-2">
          {domainLabel && (
            <span className="cut-sm bg-(--secondary) px-2 py-0.5 font-mono text-[11px] text-(--text)">
              {domainLabel}
            </span>
          )}
          <span className="font-mono text-[11px] text-(--text-muted)">{agent.slug}</span>
        </span>
      }
      lines={[
        agent.md_spec_path ? `${agent.md_spec_path} • ${agent.role}` : agent.role,
      ]}
      className="@container"
      footer={
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="-ml-2 shrink-0"
            aria-label={`Edit ${agent.name}`}
            onClick={() => onEdit(agent.slug)}
          >
            <Pencil />
          </Button>
          {!isNeuro(agent) && (
            <ConfirmButton
              variant="ghost"
              size="icon"
              className="shrink-0"
              aria-label={`Delete ${agent.name}`}
              confirmLabel="Delete agent and its reports?"
              disabled={deletePending}
              onConfirm={() => onDelete(agent.slug)}
            >
              <Trash2 />
            </ConfirmButton>
          )}
        </div>
      }
    >
      <p className="truncate text-sm text-(--text-muted)">
        {provider
          ? `${provider.name} — ${agent.model_override ?? provider.default_model}`
          : 'No provider assigned'}
      </p>
    </Card>
  )
}

export function AgentsPanel() {
  const agentsQuery = useAgentsQuery()
  const providersQuery = useProvidersQuery()
  const domainsQuery = useDomainsQuery()
  const deleteMutation = useDeleteAgentMutation()
  const [editingSlug, setEditingSlug] = useState<string | null>(null)

  const loading =
    agentsQuery.isPending || providersQuery.isPending || domainsQuery.isPending
  const failed = agentsQuery.isError || providersQuery.isError || domainsQuery.isError

  return (
    <PageSection title="Agents">
      {deleteMutation.isError && (
        <p role="alert" className="mb-3 text-sm text-(--gold-text)">
          Could not delete the agent ({deleteMutation.error.message}).
        </p>
      )}

      {loading ? (
        <div className={AGENT_GRID_CLASS} aria-busy="true">
          <Skeleton className="h-[210px] w-full bg-(--secondary)" />
          <Skeleton className="h-[210px] w-full bg-(--secondary)" />
        </div>
      ) : failed ? (
        <p role="alert" className="mt-3 text-sm text-(--gold-text)">
          Could not load agents. Is the backend running?
        </p>
      ) : agentsQuery.data.length === 0 ? (
        <p className="mt-3 text-sm text-(--text-muted)">
          No agents yet. Run <span className="font-mono">python -m app.seed</span> in backend/.
        </p>
      ) : (
        <div className={AGENT_GRID_CLASS}>
          {agentsQuery.data.map((agent) =>
            agent.slug === editingSlug ? (
              <GlassPanel key={agent.id} variant="card" padding="md" className="@container">
                <AgentForm
                  agent={agent}
                  providers={providersQuery.data ?? []}
                  domains={domainsQuery.data ?? []}
                  onClose={() => setEditingSlug(null)}
                />
              </GlassPanel>
            ) : (
              <AgentCard
                key={agent.id}
                agent={agent}
                providers={providersQuery.data ?? []}
                domains={domainsQuery.data ?? []}
                deletePending={deleteMutation.isPending}
                onDelete={(slug) => deleteMutation.mutate(slug)}
                onEdit={(slug) => setEditingSlug(slug)}
              />
            ),
          )}
        </div>
      )}
    </PageSection>
  )
}
