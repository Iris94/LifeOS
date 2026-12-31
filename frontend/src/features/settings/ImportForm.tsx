import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from 'react'
import { CoreLoader } from '@/components/feedback/CoreLoader'
import { InlineError } from '@/components/feedback/InlineError'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { useImportConversationMutation } from './api'
import type { ImportConversationResult } from './schemas'

const MAX_TEXT = 120000

interface ImportFormProps {
  /** Reports unsaved changes so the enclosing Modal can guard its backdrop. */
  onDirtyChange?: (dirty: boolean) => void
  /** Reports importing so the enclosing Modal can block closing. */
  onPendingChange?: (pending: boolean) => void
  /** Reports validity so the Modal footer Import button can disable itself. */
  onValidityChange?: (valid: boolean) => void
}

/**
 * Imports a conversation held with another AI assistant (pasted, or
 * loaded from a .md/.txt file). Neuro extracts durable notes, goals,
 * workouts and calendar events into pending proposals on the Overview;
 * nothing is saved until the user accepts them there.
 */
export function ImportForm({ onDirtyChange, onPendingChange, onValidityChange }: ImportFormProps) {
  const mutation = useImportConversationMutation()
  const fileRef = useRef<HTMLInputElement>(null)
  const [source, setSource] = useState('')
  const [text, setText] = useState('')
  const [result, setResult] = useState<ImportConversationResult | null>(null)
  const [fileError, setFileError] = useState<string | null>(null)

  const pending = mutation.isPending
  const incomplete = !text.trim() || text.length > MAX_TEXT || result !== null

  useEffect(() => {
    onDirtyChange?.(!result && (source !== '' || text !== ''))
  }, [source, text, result, onDirtyChange])
  useEffect(() => {
    onPendingChange?.(pending)
  }, [pending, onPendingChange])
  useEffect(() => {
    onValidityChange?.(!incomplete && !pending)
  }, [incomplete, pending, onValidityChange])

  const loadFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    const loaded = await file.text()
    if (loaded.length > MAX_TEXT) {
      setFileError(
        `That file is ${loaded.length.toLocaleString()} characters — over the ${MAX_TEXT.toLocaleString()} limit. Paste a single conversation instead.`,
      )
      return
    }
    setFileError(null)
    if (!source) setSource(file.name.replace(/\.[^.]+$/, ''))
    setText(loaded)
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (pending || incomplete) return
    try {
      const data = await mutation.mutateAsync({ text: text.trim(), source: source.trim() })
      setResult(data)
    } catch {
      // saveError renders the message; the pasted text stays.
    }
  }

  return (
    <div className="@container relative">
      <form
        id="import-form"
        aria-label="Import conversation"
        onSubmit={(event) => void handleSubmit(event)}
      >
        <fieldset disabled={pending || result !== null} className="grid min-w-0 grid-cols-1 gap-4">
          <label className="field-label">
            Source label (optional)
            <Input
              value={source}
              onChange={(event) => setSource(event.target.value)}
              placeholder="Gemini chat, training plan"
              autoComplete="off"
            />
          </label>

          <label className="field-label">
            Conversation
            <Textarea
              value={text}
              onChange={(event) => setText(event.target.value)}
              placeholder="Paste the conversation here, or load a .md/.txt file…"
              className="min-h-64"
            />
            <span className="text-text-muted text-xs font-normal">
              Neuro extracts durable notes, goals, workouts and events into proposals on the
              Overview. Nothing is saved until you accept them there.
            </span>
          </label>

          <div className="flex items-center gap-3">
            <span className="text-text-muted text-xs">
              {text.length.toLocaleString()} / {MAX_TEXT.toLocaleString()}
            </span>
            <Button type="button" variant="secondary" onClick={() => fileRef.current?.click()}>
              Load .md/.txt file
            </Button>
            <input
              ref={fileRef}
              type="file"
              accept=".md,.markdown,.txt,text/markdown,text/plain"
              aria-label="Load conversation from a file"
              className="sr-only"
              tabIndex={-1}
              onChange={(event) => void loadFile(event)}
            />
          </div>

          {fileError && <InlineError>{fileError}</InlineError>}
          {mutation.error && (
            <InlineError>
              Could not import that conversation ({mutation.error.message}). Try again.
            </InlineError>
          )}
          {result && (
            <p className="text-text text-sm">
              Created {result.proposals_created} proposal
              {result.proposals_created === 1 ? '' : 's'} on the Overview
              {result.dropped > 0 ? ` (${result.dropped} dropped as duplicates or invalid)` : ''}.
              Accept, reject or modify each one there — nothing is saved yet.
            </p>
          )}
        </fieldset>
      </form>

      {pending && <CoreLoader label="Importing conversation" className="rounded-chat -inset-2" />}
    </div>
  )
}
