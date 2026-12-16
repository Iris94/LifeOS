import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ConfirmButton } from './ConfirmButton'

afterEach(() => {
  vi.useRealTimers()
})

describe('ConfirmButton', () => {
  it('asks on the first click and runs the action on the second', async () => {
    const user = userEvent.setup()
    const onConfirm = vi.fn()
    render(
      <ConfirmButton confirmLabel="Delete agent and its reports?" onConfirm={onConfirm}>
        Delete
      </ConfirmButton>,
    )

    const button = screen.getByRole('button', { name: 'Delete' })
    await user.click(button)
    expect(screen.getByRole('button', { name: 'Delete agent and its reports?' })).toBeInTheDocument()
    expect(onConfirm).not.toHaveBeenCalled()

    await user.click(screen.getByRole('button', { name: 'Delete agent and its reports?' }))
    expect(onConfirm).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('button', { name: 'Delete' })).toBeInTheDocument()
  })

  it('goes back to the initial label after 4 seconds', () => {
    vi.useFakeTimers()
    const onConfirm = vi.fn()
    render(
      <ConfirmButton confirmLabel="Delete provider?" onConfirm={onConfirm}>
        Delete
      </ConfirmButton>,
    )

    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    expect(screen.getByRole('button', { name: 'Delete provider?' })).toBeInTheDocument()

    act(() => {
      vi.advanceTimersByTime(4000)
    })
    expect(screen.getByRole('button', { name: 'Delete' })).toBeInTheDocument()
    expect(onConfirm).not.toHaveBeenCalled()
  })

  it('goes back to the initial label when it loses focus', async () => {
    const user = userEvent.setup()
    const onConfirm = vi.fn()
    render(
      <ConfirmButton confirmLabel="Delete provider?" onConfirm={onConfirm}>
        Delete
      </ConfirmButton>,
    )

    const button = screen.getByRole('button', { name: 'Delete' })
    await user.click(button)
    const armed = screen.getByRole('button', { name: 'Delete provider?' })
    fireEvent.blur(armed)

    expect(screen.getByRole('button', { name: 'Delete' })).toBeInTheDocument()
    expect(onConfirm).not.toHaveBeenCalled()
  })
})
