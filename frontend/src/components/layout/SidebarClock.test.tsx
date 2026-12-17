import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { SidebarClock } from './SidebarClock'

describe('SidebarClock', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date(2026, 11, 15, 23, 45, 12))
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('shows hours, minutes and seconds', () => {
    render(<SidebarClock />)

    expect(screen.getByText('23:45:12')).toBeInTheDocument()
    expect(screen.getByText('Tue, 15 Dec')).toBeInTheDocument()
    expect(screen.getByText('Tuesday, 15 December')).toBeInTheDocument()
  })

  it('ticks forward with the wall clock', () => {
    render(<SidebarClock />)

    act(() => {
      vi.advanceTimersByTime(2000)
    })

    expect(screen.getByText('23:45:14')).toBeInTheDocument()
  })
})
