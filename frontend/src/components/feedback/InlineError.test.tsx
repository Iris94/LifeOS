import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { InlineError } from './InlineError'

describe('InlineError', () => {
  it('renders an alert with the shared error look and extra classes', () => {
    render(<InlineError className="mb-3">Could not save it.</InlineError>)
    const line = screen.getByRole('alert')
    expect(line).toHaveTextContent('Could not save it.')
    expect(line).toHaveClass('text-sm')
    expect(line).toHaveClass('text-gold-text')
    expect(line).toHaveClass('mb-3')
  })
})
