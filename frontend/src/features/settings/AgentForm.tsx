import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from 'react'
import { X } from 'lucide-react'
import { AGENT_COLOR_OPTIONS, type AgentColor } from '@/components/agent/agentAppearance'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'
import { useCreateAgentMutation, useUpdateAgentMutation } from './api'
import type { Agent, DomainOption, Provider } from './schemas'
import { InlineError } from '@/components/feedback/InlineError'

const MAX_INSTRUCTIONS = 20000

interface AgentFormProps {
  /** The agent being edited; without it the form adds a new worker agent. */
  agent?: Agent
  providers: Provider[]
  domains: DomainOption[]
  /** Called after a successful save (in a Modal), or on Cancel. */
  onClose?: () => void
  /** Reports unsaved changes so the enclosing Modal can guard its backdrop. */
  onDirtyChange?: (dirty: boolean) => void
  /** Reports saving so the enclosing Modal can block closing. */
  onPendingChange?: (pending: boolean) => void
}

function isNeuro(agent: Agent): boolean {
  return agent.role === 'orchestrator' || agent.slug === 'neuro'
}

/**
 * Adds a worker agent from typed (or .md-loaded) instructions, or edits one
 * in its card — the same form in both places, like ProviderForm. Neuro has
 * no domain and keeps its instructions in the spec file, so its form only
 * carries name, provider and model.
 */
export function AgentForm({
  agent,
  providers,
  domains,
  onClose,
  onDirtyChange,
  onPendingChange,
}: AgentFormProps) {
  const createMutation = useCreateAgentMutation()
  const updateMutation = useUpdateAgentMutation()
  const fileRef = useRef<HTMLInputElement>(null)
  const [form, setForm] = useState({
    name: agent?.name ?? '',
    domain: agent?.domain ?? '',
    provider_id: agent?.provider_id ?? '',
    model_override: agent?.model_override ?? '',
    color_key: (agent?.color_key ?? null) as AgentColor | null,
    instructions: agent?.instructions ?? '',
  })

  const neuro = agent !== undefined && isNeuro(agent)
  const domain = form.domain || domains[0]?.key || ''
  const pending = createMutation.isPending || updateMutation.isPending

  const initialSnapshot = JSON.stringify({
    name: agent?.name ?? '',
    domain: agent?.domain ?? '',
    provider_id: agent?.provider_id ?? '',
    model_override: agent?.model_override ?? '',
    color_key: agent?.color_key ?? null,
    instructions: agent?.instructions ?? '',
  })
  useEffect(() => {
    onDirtyChange?.(JSON.stringify(form) !== initialSnapshot)
  }, [form, initialSnapshot, onDirtyChange])
  useEffect(() => {
    onPendingChange?.(pending)
  }, [pending, onPendingChange])
  const saveError = agent ? updateMutation.error : createMutation.error
  const incomplete = neuro
    ? !form.name.trim()
    : !form.name.trim() ||
      !domain ||
      !form.instructions.trim() ||
      form.instructions.length > MAX_INSTRUCTIONS

  const loadFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    const text = await file.text()
    setForm((previous) => ({ ...previous, instructions: text }))
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (pending || incomplete) return
    try {
      if (agent) {
        await updateMutation.mutateAsync({
          slug: agent.slug,
          body: neuro
            ? {
                name: form.name.trim(),
                provider_id: form.provider_id || null,
                model_override: form.model_override.trim() || null,
              }
            : {
                name: form.name.trim(),
                domain,
                instructions: form.instructions.trim(),
                provider_id: form.provider_id || null,
                model_override: form.model_override.trim() || null,
                color_key: form.color_key,
              },
        })
        onClose?.()
      } else {
        await createMutation.mutateAsync({
          name: form.name.trim(),
          domain,
          instructions: form.instructions.trim(),
          provider_id: form.provider_id || null,
          model_override: form.model_override.trim() || null,
          color_key: form.color_key,
        })
        if (onClose) {
          onClose()
        } else {
          setForm({
            name: '',
            domain: '',
            provider_id: '',
            model_override: '',
            color_key: null,
            instructions: '',
          })
        }
      }
    } catch {
      // saveError renders the message; the typed values stay.
    }
  }

  return (
    <div className="@container relative">
      <form
        aria-label={agent ? `Edit ${agent.name}` : 'Add agent'}
        onSubmit={(event) => void handleSubmit(event)}
      >
        <fieldset disabled={pending} className="grid min-w-0 grid-cols-1 gap-4 @md:grid-cols-2">
          <label className="field-label">
            Name
            <Input
              value={form.name}
              onChange={(event) => setForm({ ...form, name: event.target.value })}
              placeholder={agent ? undefined : 'Body Coach'}
              autoComplete="off"
            />
          </label>

          {!neuro && (
            <label className="field-label">
              Domain
              <Select
                value={domain}
                onChange={(event) => setForm({ ...form, domain: event.target.value })}
              >
                {domains.map((option) => (
                  <option key={option.key} value={option.key}>
                    {option.label}
                  </option>
                ))}
              </Select>
            </label>
          )}

          <label className={cn('field-label', neuro && '@md:col-span-2')}>
            Provider
            <Select
              value={form.provider_id}
              onChange={(event) => setForm({ ...form, provider_id: event.target.value })}
            >
              <option value="">No provider assigned</option>
              {providers.map((provider) => (
                <option key={provider.id} value={provider.id}>
                  {provider.name} — {provider.default_model}
                </option>
              ))}
            </Select>
          </label>

          <label className="field-label">
            Model override (optional)
            <Input
              value={form.model_override}
              onChange={(event) => setForm({ ...form, model_override: event.target.value })}
              placeholder={providers.find((p) => p.id === form.provider_id)?.default_model ?? ''}
              autoComplete="off"
            />
          </label>

          {!neuro && (
            <div className="flex flex-col gap-1.5">
              <span className="text-[13px] font-medium text-text" id="agent-color-label">
                Color
              </span>
              <div
                role="group"
                aria-labelledby="agent-color-label"
                className="flex flex-wrap gap-2"
              >
                <button
                  type="button"
                  aria-label="No color"
                  aria-pressed={form.color_key === null}
                  title="No color"
                  onClick={() => setForm({ ...form, color_key: null })}
                  className={cn(
                    'flex size-8 items-center justify-center rounded-full border border-edge bg-secondary text-text-muted transition-colors hover:bg-secondary-hover',
                    form.color_key === null && 'outline-2 outline-offset-2 outline-gold',
                  )}
                >
                  <X aria-hidden="true" className="size-4" />
                </button>
                {AGENT_COLOR_OPTIONS.map(({ key, label, value }) => {
                  const pressed = form.color_key === key
                  return (
                    <button
                      key={key}
                      type="button"
                      aria-label={label}
                      aria-pressed={pressed}
                      title={label}
                      onClick={() => setForm({ ...form, color_key: pressed ? null : key })}
                      style={{ backgroundColor: value }}
                      className={cn(
                        'size-8 rounded-full transition-transform hover:scale-105',
                        pressed && 'outline-2 outline-offset-2 outline-gold',
                      )}
                    />
                  )
                })}
              </div>
            </div>
          )}

          {!neuro && (
            <>
              <label className="field-label @md:col-span-2">
                Instructions
                <Textarea
                  value={form.instructions}
                  onChange={(event) => setForm({ ...form, instructions: event.target.value })}
                  placeholder="You are a body coach. You write about training, recovery and food…"
                  className="min-h-44"
                  spellCheck={false}
                />
              </label>

              <div className="flex flex-wrap items-center justify-between gap-3 @md:col-span-2">
                <p className="text-xs text-text-muted">
                  1–2 pages work best. Sent with every call.
                </p>
                <div className="flex items-center gap-3">
                  <span className="text-xs text-text-muted">
                    {form.instructions.length.toLocaleString()} /{' '}
                    {MAX_INSTRUCTIONS.toLocaleString()}
                  </span>
                  <Button
                    type="button"
                    variant="secondary"
                    onClick={() => fileRef.current?.click()}
                  >
                    Load .md file
                  </Button>
                  <input
                    ref={fileRef}
                    type="file"
                    accept=".md,.markdown,text/markdown,text/plain"
                    aria-label="Load instructions from a Markdown file"
                    className="sr-only"
                    tabIndex={-1}
                    onChange={(event) => void loadFile(event)}
                  />
                </div>
              </div>
            </>
          )}

          {saveError && (
            <InlineError className="@md:col-span-2">
              Could not save the agent ({saveError.message}). Check the details and try again.
            </InlineError>
          )}

          <div className="flex gap-2 @md:col-span-2">
            <Button type="submit" variant="primary" disabled={incomplete} className="flex-1">
              {agent ? 'Save' : 'Add agent'}
            </Button>
            {onClose && (
              <Button type="button" variant="secondary" onClick={onClose}>
                Cancel
              </Button>
            )}
          </div>
        </fieldset>
      </form>

      {pending && <CoreLoader label="Saving agent" className="-inset-2 rounded-chat" />}
    </div>
  )
}
