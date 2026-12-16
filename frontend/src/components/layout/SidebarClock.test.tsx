import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { TooltipProvider } from '@/components/ui/tooltip'
import { SidebarClock } from './SidebarClock'

describe('SidebarClock', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date(2026, 11, 15, 23, 45, 12))
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('shows hours, minutes and seconds when expanded', () => {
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

  it('shows stacked hours and minutes when collapsed', () => {
    render(
      <TooltipProvider>
        <SidebarClock collapsed />
      </TooltipProvider>,
    )

    expect(screen.getByText('23')).toBeInTheDocument()
    expect(screen.getByText('45')).toBeInTheDocument()
    expect(screen.getByLabelText('Tuesday, 15 December · 23:45:12')).toBeInTheDocument()
  })
})
