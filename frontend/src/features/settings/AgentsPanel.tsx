import { useState } from 'react'
import { Pencil, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { Skeleton } from '@/components/ui/skeleton'
import { PageSection } from '@/components/layout/PageSection'
import { agentCardStyle } from '@/components/agent/agentAppearance'
import { Card } from '@/components/widgets/Card'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { AGENT_GRID_CLASS } from './card-grid'
import { useAgentsQuery, useDeleteAgentMutation, useDomainsQuery, useProvidersQuery } from './api'
import { AgentForm } from './AgentForm'
import type { Agent, DomainOption, Provider } from './schemas'
import { InlineError } from '@/components/feedback/InlineError'

function isNeuro(agent: Agent): boolean {
  return agent.role === 'orchestrator' || agent.slug === 'neuro'
}

interface AgentCardProps {
  agent: Agent
  providers: Provider[]
  domains: DomainOption[]
  deletePending: boolean
  onDelete: (slug: string) => void
  onEdit: (agent: Agent) => void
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
            <span className="cut-sm bg-secondary text-text px-2 py-0.5 font-mono text-[11px]">
              {domainLabel}
            </span>
          )}
          <span className="text-text-muted font-mono text-[11px]">{agent.slug}</span>
        </span>
      }
      lines={[agent.md_spec_path ? `${agent.md_spec_path} • ${agent.role}` : agent.role]}
      style={agentCardStyle(agent.color_key, isNeuro(agent))}
      className="@container"
      footer={
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="action-edit -ml-2 shrink-0"
            aria-label={`Edit ${agent.name}`}
            onClick={() => onEdit(agent)}
          >
            <Pencil />
          </Button>
          {!isNeuro(agent) && (
            <ConfirmButton
              variant="ghost"
              size="icon"
              className="action-delete shrink-0"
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
      <p className="text-text-muted truncate text-sm">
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
  const [editingAgent, setEditingAgent] = useState<Agent | null>(null)
  const [editDirty, setEditDirty] = useState(false)
  const [editPending, setEditPending] = useState(false)
  const [editValid, setEditValid] = useState(false)

  const openEdit = (agent: Agent) => {
    setEditDirty(false)
    setEditPending(false)
    setEditValid(false)
    setEditingAgent(agent)
  }
  const closeEdit = () => {
    setEditingAgent(null)
    setEditDirty(false)
    setEditPending(false)
    setEditValid(false)
  }

  const loading = agentsQuery.isPending || providersQuery.isPending || domainsQuery.isPending
  const failed = agentsQuery.isError || providersQuery.isError || domainsQuery.isError

  return (
    <>
      <PageSection title="Agents">
        {deleteMutation.isError && (
          <InlineError className="mb-3">
            Could not delete the agent ({deleteMutation.error.message}).
          </InlineError>
        )}

        {loading ? (
          <div className={AGENT_GRID_CLASS} aria-busy="true">
            <Skeleton className="bg-secondary h-[210px] w-full" />
            <Skeleton className="bg-secondary h-[210px] w-full" />
          </div>
        ) : failed ? (
          <InlineError className="mt-3">Could not load agents. Is the backend running?</InlineError>
        ) : agentsQuery.data.length === 0 ? (
          <p className="text-text-muted mt-3 text-sm">
            No agents yet. Run <span className="font-mono">python -m app.seed</span> in backend/.
          </p>
        ) : (
          <div className={AGENT_GRID_CLASS}>
            {[...agentsQuery.data]
              .sort(
                (a, b) => Number(isNeuro(b)) - Number(isNeuro(a)) || a.slug.localeCompare(b.slug),
              )
              .map((agent) => (
                <AgentCard
                  key={agent.id}
                  agent={agent}
                  providers={providersQuery.data ?? []}
                  domains={domainsQuery.data ?? []}
                  deletePending={deleteMutation.isPending}
                  onDelete={(slug) => deleteMutation.mutate(slug)}
                  onEdit={openEdit}
                />
              ))}
          </div>
        )}
      </PageSection>

      <Modal
        open={editingAgent !== null}
        onOpenChange={(open) => {
          if (!open) closeEdit()
        }}
        title={editingAgent ? `Edit ${editingAgent.name}` : ''}
        size="wide"
        dirty={editDirty}
        busy={editPending}
        footer={
          editingAgent && (
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={closeEdit}>
                Cancel
              </Button>
              <Button type="submit" form="agent-form" variant="primary" disabled={!editValid}>
                Save
              </Button>
            </div>
          )
        }
      >
        {editingAgent && (
          <AgentForm
            key={editingAgent.id}
            agent={editingAgent}
            providers={providersQuery.data ?? []}
            domains={domainsQuery.data ?? []}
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
