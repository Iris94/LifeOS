import { useState } from 'react'

import { InlineError } from '@/components/feedback/InlineError'
import { PageSection } from '@/components/layout/PageSection'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { useDocumentsQuery, useSaveResponseMutation } from './api'
import { CopyButton } from './CopyButton'
import { documentsKey, versionLabel } from './display'
import type { Project, ProjectDocument } from './schemas'

function ResponseForm({ version }: { version: ProjectDocument }) {
  const save = useSaveResponseMutation()
  const [text, setText] = useState(version.response_md)
  return (
    <PageSection title={`Response to ${versionLabel(version.version ?? 0)}`}>
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <CopyButton text={version.content_md} label="Copy the plan" />
          <p className="text-text-muted min-w-0 flex-1 text-xs">
            Give it to any coding agent, then paste its response here. The next plan starts from it.
          </p>
        </div>
        <Textarea
          aria-label="Response"
          className="min-h-32"
          maxLength={60_000}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <div className="flex justify-end">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={save.isPending || text.trim() === version.response_md}
            onClick={() => save.mutate({ id: version.id, response_md: text.trim() })}
          >
            Save response
          </Button>
        </div>
        {save.isError && (
          <InlineError>Could not save the response ({save.error.message}).</InlineError>
        )}
      </div>
    </PageSection>
  )
}

/** Takes the place of the Response section in the file while the project has
 * no repository to keep the file in. */
export function PlanResponse({ project }: { project: Project }) {
  const documents = useDocumentsQuery(project.id, documentsKey(project))
  const latest = documents.data?.find(
    (row) => row.status === 'published' && row.version === project.latest_version,
  )
  if (!latest || latest.path !== null) return null
  return <ResponseForm key={latest.id} version={latest} />
}
