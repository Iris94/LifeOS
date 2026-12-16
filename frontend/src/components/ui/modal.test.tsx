import { useState } from 'react'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { Modal } from './modal'

function overlay(): HTMLElement {
  const element = document.querySelector('[data-slot="modal-overlay"]')
  if (!element) throw new Error('modal overlay not rendered')
  return element as HTMLElement
}

describe('Modal', () => {
  it('renders the title, description, body and footer', () => {
    render(
      <Modal open onOpenChange={() => {}} title="Log workout" description="Fill it in" footer={<span>Actions</span>}>
        Form body
      </Modal>,
    )

    expect(screen.getByRole('dialog', { name: 'Log workout' })).toBeInTheDocument()
    expect(screen.getByText('Fill it in')).toBeInTheDocument()
    expect(screen.getByText('Form body')).toBeInTheDocument()
    expect(screen.getByText('Actions')).toBeInTheDocument()
  })

  it('closes on Escape and on a backdrop click when there is nothing unsaved', async () => {
    const user = userEvent.setup()
    const onOpenChange = vi.fn()
    render(
      <Modal open onOpenChange={onOpenChange} title="Log workout">
        Form body
      </Modal>,
    )

    await user.keyboard('{Escape}')
    expect(onOpenChange).toHaveBeenCalledWith(false)

    onOpenChange.mockClear()
    await user.click(overlay())
    expect(onOpenChange).toHaveBeenCalledWith(false)
  })

  it('does not close on a backdrop click while there are unsaved changes, but Escape still closes', async () => {
    const user = userEvent.setup()
    const onOpenChange = vi.fn()
    render(
      <Modal open onOpenChange={onOpenChange} title="Log workout" dirty>
        Form body
      </Modal>,
    )

    await user.click(overlay())
    expect(onOpenChange).not.toHaveBeenCalled()

    await user.keyboard('{Escape}')
    expect(onOpenChange).toHaveBeenCalledWith(false)
  })

  it('cannot be closed by anything while saving', async () => {
    const user = userEvent.setup()
    const onOpenChange = vi.fn()
    render(
      <Modal open onOpenChange={onOpenChange} title="Log workout" busyLabel="Saving workout">
        Form body
      </Modal>,
    )

    expect(screen.getByRole('button', { name: 'Close' })).toBeDisabled()
    await user.keyboard('{Escape}')
    await user.click(overlay())
    expect(onOpenChange).not.toHaveBeenCalled()
  })

  it('returns focus to the element that opened it', async () => {
    const user = userEvent.setup()

    function Harness() {
      const [open, setOpen] = useState(false)
      return (
        <>
          <button type="button" onClick={() => setOpen(true)}>
            Open card
          </button>
          <Modal open={open} onOpenChange={setOpen} title="Log workout">
            Form body
          </Modal>
        </>
      )
    }

    render(<Harness />)
    const opener = screen.getByRole('button', { name: 'Open card' })
    await user.click(opener)
    expect(screen.getByRole('dialog', { name: 'Log workout' })).toBeInTheDocument()

    await user.keyboard('{Escape}')
    expect(opener).toHaveFocus()
  })
})
