import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { useDomainsQuery } from '@/features/settings/api'
import { useLinksQuery, useSetLinkMutation } from './api'
import { InlineError } from '@/components/feedback/InlineError'

/**
 * Which domains are connected to Finances. A connected domain shows its
 * finance form and its expenses get their own chart group; disconnecting
 * only hides both — existing rows keep their domain tag in the totals.
 */
export function DomainLinksModal({ onClose }: { onClose: () => void }) {
  const linksQuery = useLinksQuery()
  const domainsQuery = useDomainsQuery()
  const setLink = useSetLinkMutation()

  const labels = new Map((domainsQuery.data ?? []).map((d) => [d.key, d.label]))

  return (
    <Modal
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      title="Connected domains"
      description="A connected domain shows a finance form on its page, and its money gets its own group in the charts."
      busyLabel={setLink.isPending ? 'Saving' : undefined}
    >
      <div className="flex flex-col gap-2">
        {(linksQuery.data ?? []).map((link) => (
          <div
            key={link.domain}
            className="border-edge flex items-center justify-between gap-3 rounded-chat border px-3 py-2"
          >
            <span className="text-text text-sm font-medium">
              {labels.get(link.domain) ?? link.domain}
            </span>
            <Button
              type="button"
              variant={link.connected ? 'primary' : 'secondary'}
              size="sm"
              aria-pressed={link.connected}
              disabled={setLink.isPending}
              onClick={() =>
                setLink.mutate({ domain: link.domain, connected: !link.connected })
              }
            >
              {link.connected ? 'Connected' : 'Connect'}
            </Button>
          </div>
        ))}
        {linksQuery.isPending && <p className="text-text-muted text-sm">Loading…</p>}
        {(linksQuery.isError || setLink.isError) && (
          <InlineError>
            Could not save the links ({(linksQuery.error ?? setLink.error)?.message}).
          </InlineError>
        )}
      </div>
    </Modal>
  )
}
