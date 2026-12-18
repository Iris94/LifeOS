import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { Select } from './select'

describe('Select', () => {
  it('wears the field look and merges extra classes', () => {
    render(
      <Select aria-label="Measure" className="laptop:w-72" defaultValue="reps">
        <option value="reps">Reps</option>
        <option value="time">Time</option>
      </Select>,
    )
    const select = screen.getByLabelText('Measure')
    expect(select.tagName).toBe('SELECT')
    expect(select).toHaveClass('field')
    expect(select).toHaveClass('laptop:w-72')
    expect(select).toHaveAttribute('data-slot', 'select')
  })
})
