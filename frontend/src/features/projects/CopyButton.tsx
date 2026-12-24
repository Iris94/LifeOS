import { useEffect, useState } from 'react'

import { Button } from '@/components/ui/button'

type Result = 'copied' | 'failed'

/** Copies a text and says for a moment how it went. */
export function CopyButton({ text, label }: { text: string; label: string }) {
  const [result, setResult] = useState<Result | null>(null)

  useEffect(() => {
    if (!result) return
    const timer = setTimeout(() => setResult(null), 2500)
    return () => clearTimeout(timer)
  }, [result])

  const copy = async () => {
    try {
      // Missing outside HTTPS and localhost, so this can throw as well.
      await navigator.clipboard.writeText(text)
      setResult('copied')
    } catch {
      setResult('failed')
    }
  }

  return (
    <Button type="button" variant="secondary" size="sm" onClick={() => void copy()}>
      {result === 'copied' ? 'Copied' : result === 'failed' ? 'Could not copy' : label}
    </Button>
  )
}
