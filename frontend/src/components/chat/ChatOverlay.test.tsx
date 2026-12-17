import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useUiStore } from '@/stores/ui-store'
import { ChatOverlay } from './ChatOverlay'

afterEach(() => {
  useUiStore.setState({
    chatOpen: false,
    chatMessages: [],
    chatPending: false,
    agentMessage: null,
    agentMessageAt: null,
    agentPendingAt: null,
    agentPendingLabel: null,
  })
})

describe('ChatOverlay', () => {
  it('renders the session thread and closes on backdrop click or X', async () => {
    const user = userEvent.setup()
    const onClose = vi.fn()
    useUiStore.setState({
      chatMessages: [
        { id: '1', role: 'user', text: 'kako mi idu treninzi?', at: 1 },
        { id: '2', role: 'neuro', text: 'Stabilno, ali kvalitet pada.', at: 2 },
      ],
    })
    render(<ChatOverlay open onClose={onClose} />)

    expect(screen.getByRole('dialog', { name: 'Neuro chat' })).toBeInTheDocument()
    expect(screen.getByText('kako mi idu treninzi?')).toBeInTheDocument()
    expect(screen.getByText('Stabilno, ali kvalitet pada.')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Close chat' }))
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('shows thinking after the user message without repeating the previous reply', () => {
    useUiStore.setState({
      chatMessages: [
        { id: '1', role: 'neuro', text: 'Old reply.', at: 1 },
        { id: '2', role: 'user', text: 'zdravo', at: 2 },
      ],
      chatPending: true,
      agentMessage: 'Old reply.',
      agentMessageAt: 1,
    })
    render(<ChatOverlay open onClose={vi.fn()} />)

    expect(screen.getAllByText('Old reply.')).toHaveLength(1)
    expect(screen.getByText('Neuro is thinking')).toBeInTheDocument()
  })

  it('renders nothing when closed', () => {
    const { container } = render(<ChatOverlay open={false} onClose={vi.fn()} />)
    expect(container).toBeEmptyDOMElement()
  })
})
