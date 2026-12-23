import { useState, type FormEvent } from 'react'

import { InlineError } from '@/components/feedback/InlineError'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Modal } from '@/components/ui/modal'
import { SegmentedPill } from '@/components/ui/segmented-pill'
import { Select } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { ColorPicker } from '@/components/widgets/ColorPicker'
import { PALETTE_KEYS, paletteOptions } from '@/components/widgets/palette'
import { useGoalsQuery } from '@/features/goals/api'
import { useDomainsQuery } from '@/features/settings/api'
import { useCreateProjectMutation, useUpdateProjectMutation } from './api'
import { STATUS_LABELS } from './display'
import { ProjectMark } from './ProjectMark'
import { RepositoryPicker } from './RepositoryPicker'
import type { Project, ProjectBody, ProjectStatus } from './schemas'

const COLOR_OPTIONS = paletteOptions(PALETTE_KEYS)
const STATUS_OPTIONS = Object.entries(STATUS_LABELS).map(([value, label]) => ({
  value: value as ProjectStatus,
  label,
}))

function initialForm(project?: Project) {
  return {
    title: project?.title ?? '',
    description: project?.description ?? '',
    status: project?.status ?? ('idea' as ProjectStatus),
    color_key: project?.color_key ?? null,
    target_date: project?.target_date ?? '',
    budget: project?.budget_bam != null ? String(project.budget_bam) : '',
    goal_id: project?.goal_id ?? '',
    repo: project?.repo_full_name ?? '',
    branch: project?.repo_branch ?? '',
    extra_domains: project?.extra_domains ?? [],
  }
}
type Form = ReturnType<typeof initialForm>

function toBody(form: Form): Partial<ProjectBody> {
  return {
    title: form.title.trim(),
    description: form.description.trim(),
    status: form.status,
    color_key: form.color_key,
    target_date: form.target_date || null,
    budget_bam: form.budget ? Number(form.budget) : null,
    goal_id: form.goal_id || null,
    extra_domains: form.extra_domains,
    repo_full_name: form.repo || null,
    // Without a branch the server follows the repository's default one.
    ...(form.branch.trim() ? { repo_branch: form.branch.trim() } : {}),
  }
}

/** Only what the user changed: linking a repository again asks GitHub. */
function changes(body: Partial<ProjectBody>, before: Partial<ProjectBody>): Partial<ProjectBody> {
  return Object.fromEntries(
    Object.entries(body).filter(
      ([key, value]) => JSON.stringify(value) !== JSON.stringify(before[key as keyof ProjectBody]),
    ),
  )
}

/** Adds or edits a project. The title is the only thing it needs. */
export function ProjectModal({
  project,
  onClose,
}: {
  project?: Project
  onClose: (saved?: Project) => void
}) {
  const create = useCreateProjectMutation()
  const update = useUpdateProjectMutation()
  const goals = useGoalsQuery()
  const domains = useDomainsQuery()
  const [initial] = useState(() => initialForm(project))
  const [form, setForm] = useState(initial)
  const set = (change: Partial<Form>) => setForm((current) => ({ ...current, ...change }))

  const incomplete = !form.title.trim() || (form.budget !== '' && !(Number(form.budget) > 0))
  const dirty = JSON.stringify(form) !== JSON.stringify(initial)
  const busy = create.isPending || update.isPending
  const error = create.error ?? update.error

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (incomplete || busy) return
    const body = toBody(form)
    if (project) {
      update.mutate(
        { id: project.id, body: changes(body, toBody(initial)) },
        { onSuccess: (saved) => onClose(saved) },
      )
    } else {
      create.mutate(body, { onSuccess: (saved) => onClose(saved) })
    }
  }

  return (
    <Modal
      open
      onOpenChange={(open) => !open && onClose()}
      size="wide"
      title={project ? 'Edit project' : 'Add project'}
      dirty={dirty}
      busyLabel={busy ? 'Saving project' : undefined}
      footer={
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={() => onClose()}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="project-form"
            variant="primary"
            disabled={incomplete || (project !== undefined && !dirty)}
          >
            {project ? 'Save changes' : 'Add project'}
          </Button>
        </div>
      }
    >
      <form
        id="project-form"
        onSubmit={handleSubmit}
        className="laptop:grid-cols-[22rem_minmax(0,1fr)] grid gap-x-8 gap-y-5"
      >
        <div className="flex min-w-0 flex-col gap-5">
          <div className="flex items-end gap-3">
            <ProjectMark title={form.title} color={form.color_key} />
            <label className="field-label min-w-0 flex-1">
              Title
              <Input
                value={form.title}
                onChange={(event) => set({ title: event.target.value })}
                placeholder="Coffee tracker"
                maxLength={200}
                autoComplete="off"
              />
            </label>
          </div>
          <ColorPicker
            options={COLOR_OPTIONS}
            value={form.color_key}
            onChange={(color_key) => set({ color_key })}
            emptyLabel="Pick one for me"
          />
          <div className="field-label">
            <span id="project-status-label">Status</span>
            <SegmentedPill
              options={STATUS_OPTIONS}
              value={form.status}
              onChange={(status) => set({ status })}
              ariaLabelledBy="project-status-label"
              className="w-full"
            />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <label className="field-label">
              Target date (optional)
              <Input
                type="date"
                value={form.target_date}
                onChange={(event) => set({ target_date: event.target.value })}
              />
            </label>
            <label className="field-label">
              Budget (KM, optional)
              <Input
                type="number"
                min="0.01"
                step="0.01"
                value={form.budget}
                onChange={(event) => set({ budget: event.target.value })}
                placeholder="100"
              />
            </label>
          </div>
          <label className="field-label">
            Goal (optional)
            <Select value={form.goal_id} onChange={(event) => set({ goal_id: event.target.value })}>
              <option value="">No goal</option>
              {(goals.data ?? []).map((goal) => (
                <option key={goal.id} value={goal.id}>
                  {goal.title}
                </option>
              ))}
            </Select>
          </label>
          <fieldset className="field-label">
            <span>Also visible in (optional)</span>
            <span className="flex flex-wrap gap-2">
              {(domains.data ?? [])
                .filter(({ key }) => key !== 'projects')
                .map(({ key, label }) => (
                  <label key={key} className="flex items-center gap-1">
                    <input
                      type="checkbox"
                      checked={form.extra_domains.includes(key)}
                      onChange={(event) =>
                        set({
                          extra_domains: event.target.checked
                            ? [...form.extra_domains, key]
                            : form.extra_domains.filter((item) => item !== key),
                        })
                      }
                    />
                    {label}
                  </label>
                ))}
            </span>
          </fieldset>
        </div>
        <div className="flex min-w-0 flex-col gap-5">
          <label className="field-label">
            What it is, in your words
            <Textarea
              rows={7}
              className="min-h-44"
              value={form.description}
              maxLength={20000}
              onChange={(event) => set({ description: event.target.value })}
              placeholder="Who it is for, what it must do first, what must stay simple"
            />
          </label>
          <RepositoryPicker
            value={form.repo}
            currentProjectId={project?.id}
            onChange={(repo) => set({ repo, branch: repo === form.repo ? form.branch : '' })}
          />
          {form.repo && (
            <label className="field-label">
              Branch
              <Input
                value={form.branch}
                onChange={(event) => set({ branch: event.target.value })}
                placeholder="The repository's default"
                maxLength={200}
                autoComplete="off"
              />
            </label>
          )}
        </div>
        {error && (
          <InlineError className="laptop:col-span-2">
            Could not save the project ({error.message}).
          </InlineError>
        )}
      </form>
    </Modal>
  )
}
