import { useEffect, useState, type FormEvent } from 'react'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import {
  failedTest,
  useCreateProviderMutation,
  useTestProviderMutation,
  useUpdateProviderMutation,
} from './api'
import type { Provider, TestConnectionResult } from './schemas'
import { InlineError } from '@/components/feedback/InlineError'

const EMPTY_FORM = { name: '', base_url: '', api_key: '', default_model: '' }

const FIELDS = [
  { key: 'name', label: 'Name', placeholder: 'DeepSeek', type: 'text', wide: false },
  {
    key: 'base_url',
    label: 'Base URL',
    placeholder: 'https://api.deepseek.com/v1',
    type: 'text',
    wide: false,
  },
  { key: 'api_key', label: 'API key', placeholder: 'sk-...', type: 'password', wide: true },
  {
    key: 'default_model',
    label: 'Default model',
    placeholder: 'deepseek-chat',
    type: 'text',
    wide: true,
  },
] as const

const PHASE_LABEL = {
  saving: 'Saving provider',
  connecting: 'Establishing connection',
} as const

interface ProviderFormProps {
  /** The provider being edited; without it the form adds a new one. */
  provider?: Provider
  /** Receives the connection test that runs right after a provider is saved. */
  onTested: (providerId: string, result: TestConnectionResult) => void
  /** Called after the test (in a Modal), or when the user cancels. */
  onClose?: () => void
  /** Reports unsaved changes so the enclosing Modal can guard its backdrop. */
  onDirtyChange?: (dirty: boolean) => void
  /** Reports saving/testing so the enclosing Modal can block closing. */
  onPendingChange?: (pending: boolean) => void
}

/**
 * Saves a provider (new or edited), then tests its connection. Used on the
 * page surface for adding and inside a provider card for editing; Name and
 * Base URL share a row when the form itself is wide enough.
 */
export function ProviderForm({
  provider,
  onTested,
  onClose,
  onDirtyChange,
  onPendingChange,
}: ProviderFormProps) {
  const createMutation = useCreateProviderMutation()
  const updateMutation = useUpdateProviderMutation()
  const testMutation = useTestProviderMutation()
  const [form, setForm] = useState(
    provider
      ? {
          name: provider.name,
          base_url: provider.base_url,
          api_key: '',
          default_model: provider.default_model,
        }
      : EMPTY_FORM,
  )
  const [phase, setPhase] = useState<keyof typeof PHASE_LABEL | null>(null)

  const initialSnapshot = JSON.stringify(
    provider
      ? {
          name: provider.name,
          base_url: provider.base_url,
          api_key: '',
          default_model: provider.default_model,
        }
      : EMPTY_FORM,
  )
  useEffect(() => {
    onDirtyChange?.(JSON.stringify(form) !== initialSnapshot)
  }, [form, initialSnapshot, onDirtyChange])
  useEffect(() => {
    onPendingChange?.(phase !== null)
  }, [phase, onPendingChange])

  const saveError = provider ? updateMutation.error : createMutation.error
  // The stored key never comes back, so an empty one means "keep it".
  const incomplete = FIELDS.some(({ key }) => !form[key].trim() && !(provider && key === 'api_key'))

  const save = () => {
    const details = {
      name: form.name.trim(),
      base_url: form.base_url.trim(),
      default_model: form.default_model.trim(),
    }
    const api_key = form.api_key.trim()
    return provider
      ? updateMutation.mutateAsync({
          id: provider.id,
          body: api_key ? { ...details, api_key } : details,
        })
      : createMutation.mutateAsync({ ...details, api_key, is_active: true })
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (phase || incomplete) return
    try {
      setPhase('saving')
      const saved = await save()
      if (!provider) setForm(EMPTY_FORM)

      setPhase('connecting')
      const result = await testMutation
        .mutateAsync(saved.id)
        .catch((error: Error) => failedTest(saved.id, error))
      onTested(saved.id, result)
      onClose?.()
    } catch {
      // saveError renders the message; the typed values stay.
    } finally {
      setPhase(null)
    }
  }

  return (
    <div className="@container relative">
      <form
        aria-label={provider ? `Edit ${provider.name}` : 'Add provider'}
        onSubmit={(event) => void handleSubmit(event)}
      >
        <fieldset
          disabled={phase !== null}
          className="grid min-w-0 grid-cols-1 gap-4 @md:grid-cols-2"
        >
          {FIELDS.map(({ key, label, placeholder, type, wide }) => (
            <label key={key} className={cn('field-label', wide && '@md:col-span-2')}>
              {label}
              <Input
                type={type}
                value={form[key]}
                onChange={(event) => setForm({ ...form, [key]: event.target.value })}
                placeholder={provider ? undefined : placeholder}
                autoComplete={type === 'password' ? 'new-password' : 'off'}
                spellCheck={false}
              />
            </label>
          ))}

          <p className="text-xs text-text-muted @md:col-span-2">
            {provider
              ? 'Leave the API key empty to keep the saved one.'
              : 'OpenAI-compatible. The key is encrypted and never shown again.'}
          </p>

          {saveError && (
            <InlineError className="@md:col-span-2">
              Could not save the provider ({saveError.message}). Check the details and try again.
            </InlineError>
          )}

          <div className="flex gap-2 @md:col-span-2">
            <Button type="submit" variant="primary" disabled={incomplete} className="flex-1">
              {provider ? 'Save' : 'Add provider'}
            </Button>
            {onClose && (
              <Button type="button" variant="secondary" onClick={onClose}>
                Cancel
              </Button>
            )}
          </div>
        </fieldset>
      </form>

      {phase && <CoreLoader label={PHASE_LABEL[phase]} className="-inset-2 rounded-chat" />}
    </div>
  )
}
