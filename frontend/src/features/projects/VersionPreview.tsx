import { MarkdownText } from '@/components/data/MarkdownText'
import { InlineError } from '@/components/feedback/InlineError'
import { Skeleton } from '@/components/ui/skeleton'
import { useDocumentQuery } from './api'

/** The text of a version: a proposed one, or the file in the repository. */
export function VersionPreview({ documentId }: { documentId: string }) {
  const query = useDocumentQuery(documentId)
  if (query.isPending) return <Skeleton className="bg-secondary h-64 w-full" />
  if (query.isError) {
    return <InlineError>Could not load this version ({query.error.message}).</InlineError>
  }
  return <MarkdownText className="mx-auto w-full max-w-3xl">{query.data.content_md}</MarkdownText>
}
