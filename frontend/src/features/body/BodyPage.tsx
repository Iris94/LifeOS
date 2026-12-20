import { useState } from 'react'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageSection } from '@/components/layout/PageSection'
import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { Skeleton } from '@/components/ui/skeleton'
import { ConfirmButton } from '@/components/widgets/ConfirmButton'
import { useDeleteTemplateMutation, useTemplatesQuery } from './api'
import { FoodPanel } from './FoodPanel'
import { HistoryPanel } from './HistoryPanel'
import { ProgressPanel } from './ProgressPanel'
import { WorkoutEditor } from './WorkoutEditor'
import { WorkoutGrid } from './WorkoutGrid'
import { WorkoutLogger } from './WorkoutLogger'
import { DomainFinanceSummary } from '@/features/finances/DomainFinanceSummary'
import { ENVIRONMENT_LABELS, type WorkoutTemplate } from './schemas'
import { InlineError } from '@/components/feedback/InlineError'

type EditorState = { open: false } | { open: true; template: WorkoutTemplate | null }

/**
 * Body route: workout templates on top, then progress and food side by
 * side, then the history. Clicking a workout card opens its log form;
 * Edit and Delete live in that modal's footer, away from the main action.
 */
export function BodyPage() {
  const templatesQuery = useTemplatesQuery()
  const deleteTemplateMutation = useDeleteTemplateMutation()
  const [editor, setEditor] = useState<EditorState>({ open: false })
  const [editorDirty, setEditorDirty] = useState(false)
  const [editorPending, setEditorPending] = useState(false)
  const [editorValid, setEditorValid] = useState(false)
  const [selected, setSelected] = useState<WorkoutTemplate | null>(null)
  const [loggerDirty, setLoggerDirty] = useState(false)
  const [loggerPending, setLoggerPending] = useState(false)
  const [loggerValid, setLoggerValid] = useState(false)

  const openEditor = (template: WorkoutTemplate | null) => {
    setEditorDirty(false)
    setEditorPending(false)
    setEditorValid(false)
    setEditor({ open: true, template })
  }

  const openTemplate = (template: WorkoutTemplate) => {
    setLoggerDirty(false)
    setLoggerPending(false)
    setLoggerValid(false)
    setSelected(template)
  }

  const closeLogger = () => {
    setSelected(null)
    setLoggerDirty(false)
    setLoggerPending(false)
  }

  return (
    <PageContainer grid>
      <PageSection title="Workouts" className="col-span-12">
        {templatesQuery.isPending ? (
          <div className="button-card-grid" aria-busy="true">
            {[0, 1, 2, 3].map((index) => (
              <Skeleton key={index} className="bg-secondary h-44 w-full" />
            ))}
          </div>
        ) : templatesQuery.isError ? (
          <InlineError>
            Could not load workouts ({templatesQuery.error.message}). Is the backend running?
          </InlineError>
        ) : (
          <WorkoutGrid
            templates={templatesQuery.data}
            onAdd={() => openEditor(null)}
            onOpen={openTemplate}
          />
        )}
      </PageSection>

      <hr className="rule-fade col-span-12" />

      <PageSection title="Progress" className="laptop:col-span-6 col-span-12">
        <ProgressPanel />
      </PageSection>

      <PageSection title="Food" className="laptop:col-span-6 col-span-12">
        <FoodPanel />
      </PageSection>

      <DomainFinanceSummary domain="body" />

      <hr className="rule-fade col-span-12" />

      <PageSection title="History" className="col-span-12">
        <HistoryPanel />
      </PageSection>

      <Modal
        open={editor.open}
        onOpenChange={(open) => {
          if (!open) setEditor({ open: false })
        }}
        size="wide"
        title={editor.open && editor.template ? 'Edit workout' : 'Add workout'}
        dirty={editorDirty}
        busyLabel={editorPending ? 'Saving workout' : undefined}
        footer={
          editor.open && (
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setEditor({ open: false })}>
                Cancel
              </Button>
              <Button
                type="submit"
                form="workout-editor-form"
                variant="primary"
                disabled={!editorValid}
              >
                {editor.template ? 'Save workout' : 'Add workout'}
              </Button>
            </div>
          )
        }
      >
        {editor.open && (
          <WorkoutEditor
            key={editor.template?.id ?? 'new'}
            template={editor.template ?? undefined}
            onClose={() => setEditor({ open: false })}
            onDirtyChange={setEditorDirty}
            onPendingChange={setEditorPending}
            onValidityChange={setEditorValid}
          />
        )}
      </Modal>

      <Modal
        open={selected !== null}
        onOpenChange={(open) => {
          if (!open) closeLogger()
        }}
        title={selected?.name ?? ''}
        description={
          selected
            ? `${ENVIRONMENT_LABELS[selected.environment]}${selected.is_timed ? ' • Timed' : ''}`
            : undefined
        }
        dirty={loggerDirty}
        busyLabel={loggerPending ? 'Saving workout log' : undefined}
        footer={
          selected && (
            <div className="flex w-full items-center justify-between gap-3">
              <div className="flex gap-2">
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => {
                    const template = selected
                    closeLogger()
                    openEditor(template)
                  }}
                >
                  Edit
                </Button>
                <ConfirmButton
                  variant="ghost"
                  className="text-gold-text"
                  confirmLabel="Delete this workout?"
                  disabled={deleteTemplateMutation.isPending}
                  onConfirm={() => {
                    void deleteTemplateMutation.mutateAsync(selected.id).then(closeLogger, () => {})
                  }}
                >
                  Delete
                </ConfirmButton>
              </div>
              <Button
                type="submit"
                form="workout-logger-form"
                variant="primary"
                disabled={!loggerValid || loggerPending}
              >
                Log workout
              </Button>
            </div>
          )
        }
      >
        {selected && (
          <>
            {deleteTemplateMutation.isError && (
              <InlineError className="mb-3">
                Could not delete the workout ({deleteTemplateMutation.error.message}).
              </InlineError>
            )}
            <WorkoutLogger
              key={selected.id}
              template={selected}
              onClose={closeLogger}
              onDirtyChange={setLoggerDirty}
              onPendingChange={setLoggerPending}
              onValidityChange={setLoggerValid}
            />
          </>
        )}
      </Modal>
    </PageContainer>
  )
}
