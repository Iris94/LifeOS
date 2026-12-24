import { MarkdownText } from '@/components/data/MarkdownText'
import { InlineError } from '@/components/feedback/InlineError'
import { Skeleton } from '@/components/ui/skeleton'
import { useDocumentQuery } from './api'
import { CopyButton } from './CopyButton'

/** The text of a version: a proposed one, or the file in the repository. */
export function VersionPreview({
  documentId,
  copy = false,
}: {
  documentId: string
  /** Offers the whole text for a coding agent. */
  copy?: boolean
}) {
  const query = useDocumentQuery(documentId)
  if (query.isPending) return <Skeleton className="bg-secondary h-64 w-full" />
  if (query.isError) {
    return <InlineError>Could not load this version ({query.error.message}).</InlineError>
  }
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col items-start gap-5">
      {copy && <CopyButton text={query.data.content_md} label="Copy the plan" />}
      <MarkdownText className="w-full">{query.data.content_md}</MarkdownText>
    </div>
  )
}
