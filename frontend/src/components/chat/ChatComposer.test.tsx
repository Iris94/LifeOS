import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { ChatComposer } from './ChatComposer'

describe('ChatComposer', () => {
  it('starts as a slim single-line dock (no tall field minimum)', () => {
    render(<ChatComposer onSend={vi.fn()} />)
    const input = screen.getByLabelText('Message to Neuro')
    // .field gives textareas min-h-24; the composer must override it
    // or the dock floats ~100px tall over the chat content.
    expect(input.className).toContain('min-h-0')
  })

  it('sends trimmed text on Enter', async () => {
    const user = userEvent.setup()
    const onSend = vi.fn()
    render(<ChatComposer onSend={onSend} />)

    const input = screen.getByLabelText('Message to Neuro')
    await user.click(input)
    await user.type(input, '  Hello Neuro  {Enter}')

    expect(onSend).toHaveBeenCalledTimes(1)
    expect(onSend).toHaveBeenCalledWith('Hello Neuro')
  })

  it('does not send empty or whitespace-only text', async () => {
    const user = userEvent.setup()
    const onSend = vi.fn()
    render(<ChatComposer onSend={onSend} />)

    const input = screen.getByLabelText('Message to Neuro')
    await user.click(input)
    await user.type(input, '   {Enter}')

    expect(onSend).not.toHaveBeenCalled()
  })

  it('does not send on Shift+Enter (newline)', async () => {
    const user = userEvent.setup()
    const onSend = vi.fn()
    render(<ChatComposer onSend={onSend} />)

    const input = screen.getByLabelText('Message to Neuro')
    await user.click(input)
    await user.type(input, 'line one{Shift>}{Enter}{/Shift}')

    expect(onSend).not.toHaveBeenCalled()
  })
})
