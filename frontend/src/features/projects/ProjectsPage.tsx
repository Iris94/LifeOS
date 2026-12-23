import { useState } from 'react'
import { useSearchParams } from 'react-router'

import { InlineError } from '@/components/feedback/InlineError'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageSection } from '@/components/layout/PageSection'
import { Skeleton } from '@/components/ui/skeleton'
import { AddCardButton } from '@/components/widgets/AddCardButton'
import { CardButton } from '@/components/widgets/CardButton'
import { DomainFinanceSummary } from '@/features/finances/DomainFinanceSummary'
import { useProjectsQuery } from './api'
import { factsLine, STATUS_LABELS } from './display'
import { ProjectDetail } from './ProjectDetail'
import { ProjectMark } from './ProjectMark'
import { ProjectModal } from './ProjectModal'
import type { Project } from './schemas'

function ProjectCard({ project, onOpen }: { project: Project; onOpen: () => void }) {
  const news = project.working
    ? 'The agent is working on it'
    : project.waiting_document_id
      ? 'A new version waits for you'
      : project.work_failed
        ? 'The last run failed'
        : null
  return (
    <CardButton onClick={onOpen}>
      <span className="flex w-full items-center gap-3">
        <ProjectMark title={project.title} color={project.color_key} />
        <span className="min-w-0 flex-1">
          <span className="font-heading text-text line-clamp-2 text-base leading-tight font-semibold">
            {project.title}
          </span>
          <span className="text-text-muted mt-1 block font-mono text-[0.7rem]">
            {[STATUS_LABELS[project.status], factsLine(project)].filter(Boolean).join(' • ')}
          </span>
        </span>
      </span>
      <span className="text-text-muted mt-3 line-clamp-3 text-sm">
        {/* Markdown signs would only be noise in three lines. */}
        {(project.progress_md || project.description).replace(/^\s*[-+] |[#*`>]/gm, '')}
      </span>
      {news && <span className="text-gold-text mt-auto pt-3 text-sm font-medium">{news}</span>}
    </CardButton>
  )
}

/** Coding projects, from an idea to done. One is opened in place of the
 * cards; its id is in the address, so the Overview can lead to it. */
export function ProjectsPage() {
  const projectsQuery = useProjectsQuery()
  const [params, setParams] = useSearchParams()
  const [editing, setEditing] = useState<Project | 'new' | null>(null)
  const open = (id: string | null) => setParams(id ? { project: id } : {})

  const projects = projectsQuery.data ?? []
  const current = projects.find((project) => project.id === params.get('project'))
  const isDone = (project: Project) => project.status === 'done'
  const finished = projects.filter(isDone)
  const unfinished = projects.filter((project) => !isDone(project))
  const cards = (rows: Project[]) =>
    rows.map((project) => (
      <ProjectCard key={project.id} project={project} onOpen={() => open(project.id)} />
    ))

  return (
    <PageContainer grid>
      {current ? (
        <ProjectDetail
          key={current.id}
          project={current}
          onBack={() => open(null)}
          onEdit={() => setEditing(current)}
        />
      ) : (
        <>
          <div className="button-card-grid col-span-12">
            <AddCardButton title="Add project" onClick={() => setEditing('new')} />
          </div>
          <PageSection title="Projects" className="col-span-12">
            {projectsQuery.isError && (
              <InlineError className="mb-3">
                Could not load projects ({projectsQuery.error.message}).
              </InlineError>
            )}
            <div className="button-card-grid" aria-busy={projectsQuery.isPending}>
              {projectsQuery.isPending ? (
                <Skeleton className="bg-secondary h-44 w-full" />
              ) : (
                cards(unfinished)
              )}
            </div>
            {projectsQuery.isSuccess && unfinished.length === 0 && (
              <p className="text-text-muted text-sm">No open projects.</p>
            )}
          </PageSection>
          {finished.length > 0 && (
            <PageSection title="Finished" className="col-span-12">
              <div className="button-card-grid">{cards(finished)}</div>
            </PageSection>
          )}
          <DomainFinanceSummary domain="projects" />
        </>
      )}

      {editing && (
        <ProjectModal
          project={editing === 'new' ? undefined : editing}
          onClose={(saved) => {
            setEditing(null)
            if (saved) open(saved.id)
          }}
        />
      )}
    </PageContainer>
  )
}
