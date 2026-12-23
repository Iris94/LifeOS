import { describe, expect, it } from 'vitest'

import { cleanSpeakable } from './speech'

describe('cleanSpeakable', () => {
  it('removes code fences, links and markdown marks but keeps the words', () => {
    const out = cleanSpeakable(
      'Done. Run ```\nnpm run dev\n``` then see [the docs](https://example.test/x) and `code`.',
    )
    expect(out).not.toContain('npm run dev')
    expect(out).toContain('Code omitted')
    expect(out).toContain('the docs')
    expect(out).not.toContain('https://')
    expect(out).toContain('code')
  })

  it('caps long text at a sentence boundary', () => {
    const sentence = 'This is a reasonably long sentence full of small words. '
    const out = cleanSpeakable(sentence.repeat(40))
    expect(out.length).toBeLessThanOrEqual(900)
    expect(out.endsWith('.')).toBe(true)
  })

  it('returns empty for markup-only text', () => {
    expect(cleanSpeakable('```\nonly code\n```')).toBe('Code omitted.')
  })
})
