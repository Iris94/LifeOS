import { useState, type FormEvent, type ReactNode } from 'react'
import { ArrowLeft, Pencil, Trash2 } from 'lucide-react'

import { agentColorValue } from '@/components/agent/agentAppearance'
import { DomainAvatar } from '@/components/agent/DomainAvatar'
import { MarkdownText } from '@/components/data/MarkdownText'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { InlineError } from '@/components/feedback/InlineError'
import { PageSection } from '@/components/layout/PageSection'
import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { Textarea } from '@/components/ui/textarea'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { GlassPanel } from '@/components/widgets/GlassPanel'
import {
  useAcceptProposalMutation,
  useProposalsQuery,
  useRejectProposalMutation,
} from '@/features/briefing/api'
import { ProposalModal } from '@/features/briefing/ProposalModal'
import type { AgentProposal } from '@/features/briefing/schemas'
import { useModifyProposal } from '@/features/briefing/useModifyProposal'
import { useAgentsQuery } from '@/features/settings/api'
import { formatDayMonth } from '@/lib/format'
import {
  useDeleteProjectMutation,
  useDocumentsQuery,
  useOrderWorkMutation,
  useUpdateProjectMutation,
} from './api'
import { AGENTS_SNIPPET, ITEM_LABELS, moneyLine, STATUS_LABELS, versionLabel } from './display'
import { ProjectMark } from './ProjectMark'
import { VersionPreview } from './VersionPreview'
import type { Project, ProjectDocument } from './schemas'

/** What is known about the project, always in the same five places. */
function Facts({ project }: { project: Project }) {
  const facts: [string, ReactNode][] = [
    ['Status', STATUS_LABELS[project.status]],
    [
      'Version',
      project.latest_version === null ? 'None yet' : versionLabel(project.latest_version),
    ],
    ['Due', project.target_date ? formatDayMonth(project.target_date) : 'No date'],
    ['Budget', moneyLine(project)],
    [
      'Repository',
      project.repo_full_name ? (
        <a
          href={`https://github.com/${project.repo_full_name}/tree/${project.repo_branch}`}
          target="_blank"
          rel="noreferrer"
          title={`${project.repo_full_name}, ${project.repo_branch}`}
          className="text-gold-text underline underline-offset-4"
        >
          {project.repo_full_name.split('/').at(-1)}, {project.repo_branch}
        </a>
      ) : (
        'Not linked'
      ),
    ],
  ]
  return (
    <GlassPanel as="section" padding="none" aria-label="Facts" className="col-span-12">
      <dl className="laptop:grid-cols-5 grid grid-cols-2">
        {facts.map(([label, value]) => (
          <div
            key={label}
            className="border-table-line laptop:border-b-0 laptop:border-r max-laptop:last:col-span-2 min-w-0 border-b px-5 py-3 last:border-0"
          >
            <dt className="text-text-muted text-xs">{label}</dt>
            <dd className="text-text mt-0.5 truncate text-sm font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
    </GlassPanel>
  )
}

function Progress({ project }: { project: Project }) {
  const update = useUpdateProjectMutation()
  const [draft, setDraft] = useState<string | null>(null)
  const save = (progress_md: string) =>
    update.mutate({ id: project.id, body: { progress_md } }, { onSuccess: () => setDraft(null) })

  return (
    <PageSection title="Where it stands">
      {draft === null ? (
        project.progress_md ? (
          <MarkdownText>{project.progress_md}</MarkdownText>
        ) : (
          <p className="text-text-muted text-sm">
            Nothing yet. The agent writes it after its first look at the repository, or you can.
          </p>
        )
      ) : (
        <div className="flex flex-col gap-3">
          <Textarea
            aria-label="Where it stands"
            className="min-h-32"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" size="sm" onClick={() => setDraft(null)}>
              Cancel
            </Button>
            <Button
              type="button"
              variant="primary"
              size="sm"
              disabled={update.isPending}
              onClick={() => save(draft)}
            >
              Save
            </Button>
          </div>
        </div>
      )}
      {draft === null && (
        <div className="mt-2 -ml-3 flex flex-wrap gap-1">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setDraft(project.progress_md)}
          >
            Correct it
          </Button>
          {project.progress_previous_md && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              disabled={update.isPending}
              onClick={() => save(project.progress_previous_md)}
            >
              Take back the last change
            </Button>
          )}
        </div>
      )}
      {update.isError && (
        <InlineError className="mt-2">Could not save it ({update.error.message}).</InlineError>
      )}
    </PageSection>
  )
}

/** Orders for the agent: one answer now, or a thorough version at night. */
function Work({
  project,
  onReview,
  waitingTitle,
}: {
  project: Project
  onReview?: () => void
  waitingTitle?: string | null
}) {
  const order = useOrderWorkMutation()
  const update = useUpdateProjectMutation()
  const [request, setRequest] = useState('')
  const waits = project.waiting_document_id !== null
  const send = (when: 'now' | 'tonight') =>
    order.mutate(
      { id: project.id, request: request.trim(), when },
      { onSuccess: () => setRequest('') },
    )
  const error = order.error ?? update.error

  return (
    <section aria-label="Work">
      {project.working ? (
        <CoreLoader variant="inline" size={44} label="The agent is working on it" />
      ) : waits ? (
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-text text-sm">
            A new version waits for your decision.
            {waitingTitle && <span className="text-text-muted block">{waitingTitle}</span>}
          </p>
          <Button type="button" variant="primary" size="sm" disabled={!onReview} onClick={onReview}>
            Review it
          </Button>
        </div>
      ) : (
        <form
          onSubmit={(event: FormEvent) => {
            event.preventDefault()
            send('now')
          }}
          className="flex flex-col gap-3"
        >
          <label className="field-label">
            What should it work out?
            <Textarea
              value={request}
              maxLength={4000}
              onChange={(event) => setRequest(event.target.value)}
              placeholder="How should login work?"
            />
          </label>
          <p className="text-text-muted text-xs">
            Now is short and cheap; empty only checks the repository and updates where it stands,
            unless the plan has to change. Tonight is long and thorough.
          </p>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="primary" size="sm" disabled={order.isPending}>
              Work on it now
            </Button>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={order.isPending || !request.trim()}
              onClick={() => send('tonight')}
            >
              Tonight
            </Button>
          </div>
        </form>
      )}
      {project.nightly_request && (
        <p className="text-text mt-3 text-sm">
          Tonight: {project.nightly_request}{' '}
          <Button
            type="button"
            variant="link"
            size="sm"
            disabled={update.isPending}
            onClick={() => update.mutate({ id: project.id, body: { nightly_request: null } })}
          >
            Cancel it
          </Button>
        </p>
      )}
      {!project.working && project.work_note && (
        <p
          role={project.work_failed ? 'alert' : undefined}
          className={
            project.work_failed ? 'text-gold-text mt-3 text-sm' : 'text-text-muted mt-3 text-sm'
          }
        >
          {project.work_failed
            ? `The last run failed: ${project.work_note}`
            : `Last run: ${project.work_note}`}
        </p>
      )}
      {error && <InlineError className="mt-2">Could not do this ({error.message}).</InlineError>}

      <label className="text-text mt-5 flex items-start gap-3 text-sm">
        <input
          type="checkbox"
          className="mt-1"
          checked={project.nightly_enabled}
          disabled={update.isPending}
          onChange={(event) =>
            update.mutate({ id: project.id, body: { nightly_enabled: event.target.checked } })
          }
        />
        <span>
          Work every night
          <span className="text-text-muted block text-xs">
            Only when there are new commits. A night without them costs nothing.
          </span>
        </span>
      </label>
    </section>
  )
}

function Repository({ project }: { project: Project }) {
  const [copied, setCopied] = useState(false)
  if (!project.repo_full_name) return null
  return (
    <PageSection title="Repository">
      <p className="text-text text-sm">
        {project.last_checked_at
          ? `Last checked ${formatDayMonth(project.last_checked_at.slice(0, 10))}`
          : 'Not checked yet'}
      </p>
      <Button
        type="button"
        variant="secondary"
        size="sm"
        className="mt-3"
        onClick={() =>
          void navigator.clipboard.writeText(AGENTS_SNIPPET).then(() => setCopied(true))
        }
      >
        {copied ? 'Copied' : 'Copy the text for AGENTS.md'}
      </Button>
      <p className="text-text-muted mt-2 text-xs">
        It tells your coding agent to follow the plan and to answer in the same file.
      </p>
    </PageSection>
  )
}

function Versions({ project }: { project: Project }) {
  const documents = useDocumentsQuery(
    project.id,
    `${project.latest_version}-${project.waiting_document_id}`,
  )
  const [open, setOpen] = useState<ProjectDocument | null>(null)
  const versions = (documents.data ?? []).filter((row) => row.status === 'published')
  if (documents.isError) {
    return <InlineError>Could not load the versions ({documents.error.message}).</InlineError>
  }
  if (versions.length === 0) return null
  return (
    <PageSection title="Versions">
      <ul className="flex flex-col">
        {versions.map((row) => (
          <li key={row.id} className="border-table-line border-b last:border-b-0">
            <button
              type="button"
              className="hover:bg-secondary-hover flex w-full items-baseline gap-3 px-2 py-2.5 text-left text-sm"
              onClick={() => setOpen(row)}
            >
              <span className="text-gold-text font-mono">{versionLabel(row.version ?? 0)}</span>
              <span className="text-text min-w-0 flex-1 truncate">{row.title}</span>
              <span className="text-text-muted text-xs">
                {formatDayMonth(row.created_at.slice(0, 10))}
              </span>
            </button>
          </li>
        ))}
      </ul>
      {open && (
        <Modal
          open
          size="wide"
          onOpenChange={(isOpen) => !isOpen && setOpen(null)}
          title={`${versionLabel(open.version ?? 0)}: ${open.title}`}
          description={open.path ?? undefined}
        >
          <VersionPreview documentId={open.id} />
        </Modal>
      )}
    </PageSection>
  )
}

/** The agent's open question for this project, answered where it belongs. */
function ProjectQuestion({ proposal }: { proposal: AgentProposal }) {
  const accept = useAcceptProposalMutation()
  const reject = useRejectProposalMutation()
  const [answer, setAnswer] = useState('')
  const busy = accept.isPending || reject.isPending
  const error = accept.error ?? reject.error
  return (
    <div className="flex flex-col gap-2">
      <p className="text-text text-sm">{String(proposal.payload.question ?? '')}</p>
      <Textarea
        aria-label="Answer"
        rows={3}
        maxLength={4000}
        value={answer}
        onChange={(event) => setAnswer(event.target.value)}
        placeholder="Your answer joins the project description"
      />
      <div className="flex justify-end gap-2">
        <Button
          type="button"
          variant="ghost"
          size="sm"
          disabled={busy}
          onClick={() => reject.mutate(proposal.id)}
        >
          Do not ask again
        </Button>
        <Button
          type="button"
          variant="primary"
          size="sm"
          disabled={busy || !answer.trim()}
          onClick={() => accept.mutate({ id: proposal.id, answer: { text: answer.trim() } })}
        >
          Answer
        </Button>
      </div>
      {error && <InlineError>Could not save this answer ({error.message}).</InlineError>}
    </div>
  )
}

/** Everything the agent does for the project, in one panel. */
function AgentPanel({
  project,
  onReview,
  waitingTitle,
  questions,
}: {
  project: Project
  onReview?: () => void
  waitingTitle?: string | null
  questions: AgentProposal[]
}) {
  const agent = useAgentsQuery().data?.find((row) => row.domain === 'projects')
  return (
    <GlassPanel className="laptop:col-span-5 desktop:col-span-4 col-span-12 flex flex-col gap-5 self-start">
      <div className="flex items-center gap-3">
        <DomainAvatar domain="projects" color={agentColorValue(agent?.color_key)} size={2} />
        <h2 className="font-heading text-text text-base font-semibold">
          {agent?.name ?? 'Projects agent'}
        </h2>
      </div>
      <Work project={project} onReview={onReview} waitingTitle={waitingTitle} />
      {questions.length > 0 && (
        <div className="flex flex-col gap-2">
          <h3 className="text-text-muted text-xs">{agent?.name ?? 'Projects agent'} asks</h3>
          {questions.map((proposal) => (
            <ProjectQuestion key={proposal.id} proposal={proposal} />
          ))}
        </div>
      )}
      <Versions project={project} />
      <Repository project={project} />
    </GlassPanel>
  )
}

/** One open project, in place of the cards. */
export function ProjectDetail({
  project,
  onBack,
  onEdit,
}: {
  project: Project
  onBack: () => void
  onEdit: () => void
}) {
  const remove = useDeleteProjectMutation()
  const proposals = useProposalsQuery('pending')
  const modifyProposal = useModifyProposal()
  const [reviewing, setReviewing] = useState<AgentProposal | null>(null)
  const waiting = proposals.data?.find(
    (row) => row.payload.document_id === project.waiting_document_id,
  )
  const questions = (proposals.data ?? []).filter(
    (row) => row.kind === 'project_question' && row.payload.project_id === project.id,
  )

  return (
    <>
      <div className="laptop:pr-24 col-span-12 flex flex-wrap items-center gap-x-4 gap-y-2">
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="-ml-2"
          aria-label="All projects"
          onClick={onBack}
        >
          <ArrowLeft />
        </Button>
        <ProjectMark title={project.title} color={project.color_key} large />
        <h2 className="font-heading text-text line-clamp-2 min-w-0 flex-1 text-xl font-semibold">
          {project.title}
        </h2>
        <span className="ml-auto flex gap-1">
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="action-edit"
            aria-label={`Edit ${project.title}`}
            onClick={onEdit}
          >
            <Pencil />
          </Button>
          <ConfirmButton
            variant="ghost"
            size="icon"
            className="action-delete"
            aria-label={`Delete ${project.title}`}
            confirmLabel="Delete this project?"
            disabled={remove.isPending}
            onConfirm={() => remove.mutate(project.id, { onSuccess: onBack })}
          >
            <Trash2 />
          </ConfirmButton>
        </span>
      </div>
      {remove.isError && (
        <InlineError className="col-span-12">
          Could not delete the project ({remove.error.message}).
        </InlineError>
      )}

      <Facts project={project} />

      <div className="laptop:col-span-7 desktop:col-span-8 col-span-12 flex flex-col gap-8">
        <Progress project={project} />
        {project.items.length > 0 && (
          <PageSection title="Work items">
            <ul className="flex flex-col">
              {project.items.map((item) => (
                <li
                  key={item.id}
                  className="border-table-line flex gap-3 border-b py-2.5 text-sm last:border-b-0"
                >
                  <span className="text-gold-text w-12 shrink-0 font-mono">{item.id}</span>
                  <span className="min-w-0 flex-1">
                    <span className="text-text">{item.text}</span>
                    {(item.note || item.done_when) && (
                      <span className="text-text-muted block text-xs">
                        {item.note || `Done when: ${item.done_when}`}
                      </span>
                    )}
                  </span>
                  <span className="text-text-muted shrink-0 text-xs">
                    {ITEM_LABELS[item.status] ?? item.status}
                  </span>
                </li>
              ))}
            </ul>
          </PageSection>
        )}
        {project.description && (
          <PageSection title="What it is">
            <p className="text-text text-sm leading-relaxed whitespace-pre-line">
              {project.description}
            </p>
          </PageSection>
        )}
      </div>

      <AgentPanel
        project={project}
        onReview={waiting && (() => setReviewing(waiting))}
        waitingTitle={waiting?.title}
        questions={questions}
      />

      {reviewing && (
        <ProposalModal
          proposal={reviewing}
          onClose={() => setReviewing(null)}
          onModify={(proposal) => {
            setReviewing(null)
            modifyProposal(proposal)
          }}
        />
      )}
    </>
  )
}
