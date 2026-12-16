import { useState, type FormEvent } from 'react'
import { Plus } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { useCreateProviderMutation } from './api'

const EMPTY_FORM = { name: '', base_url: '', api_key: '', default_model: '' }

/** Square icon button that opens the add-provider modal. */
export function AddProviderDialog() {
  const createMutation = useCreateProviderMutation()
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState(EMPTY_FORM)

  const handleOpenChange = (nextOpen: boolean) => {
    setOpen(nextOpen)
    if (nextOpen) createMutation.reset()
  }

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    createMutation.mutate(
      {
        name: form.name.trim(),
        base_url: form.base_url.trim(),
        api_key: form.api_key,
        default_model: form.default_model.trim(),
        is_active: true,
      },
      {
        onSuccess: () => {
          setForm(EMPTY_FORM)
          setOpen(false)
        },
      },
    )
  }

  const formIncomplete =
    !form.name.trim() || !form.base_url.trim() || !form.api_key || !form.default_model.trim()

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogTrigger asChild>
        <Button
          type="button"
          variant="glass"
          size="icon"
          className="size-10 rounded-xl"
          aria-label="Add AI provider"
        >
          <Plus />
        </Button>
      </DialogTrigger>
      <DialogContent>
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <DialogHeader>
            <DialogTitle>Add AI provider</DialogTitle>
            <DialogDescription>
              OpenAI-compatible providers. The key is encrypted at rest and never shown again after
              saving.
            </DialogDescription>
          </DialogHeader>

          <div className="flex flex-col gap-3">
            <label className="flex flex-col gap-1.5 text-sm text-(--text-muted)">
              Name
              <Input
                value={form.name}
                onChange={(event) => setForm({ ...form, name: event.target.value })}
                placeholder="DeepSeek"
                autoComplete="off"
              />
            </label>
            <label className="flex flex-col gap-1.5 text-sm text-(--text-muted)">
              Base URL
              <Input
                value={form.base_url}
                onChange={(event) => setForm({ ...form, base_url: event.target.value })}
                placeholder="https://api.deepseek.com/v1"
                autoComplete="off"
              />
            </label>
            <label className="flex flex-col gap-1.5 text-sm text-(--text-muted)">
              API key
              <Input
                type="password"
                value={form.api_key}
                onChange={(event) => setForm({ ...form, api_key: event.target.value })}
                placeholder="sk-..."
                autoComplete="off"
              />
            </label>
            <label className="flex flex-col gap-1.5 text-sm text-(--text-muted)">
              Default model
              <Input
                value={form.default_model}
                onChange={(event) => setForm({ ...form, default_model: event.target.value })}
                placeholder="deepseek-chat"
                autoComplete="off"
              />
            </label>
          </div>

          {createMutation.isError && (
            <p role="alert" className="text-sm text-(--accent)">
              Could not add the provider ({createMutation.error.message}). Check the details and try
              again.
            </p>
          )}

          <DialogFooter>
            <DialogClose asChild>
              <Button type="button" variant="ghost">
                Cancel
              </Button>
            </DialogClose>
            <Button type="submit" disabled={createMutation.isPending || formIncomplete}>
              {createMutation.isPending ? 'Adding…' : 'Add provider'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
