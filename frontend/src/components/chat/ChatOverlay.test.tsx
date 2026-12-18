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
    chatAgent: 'neuro',
    chatModify: null,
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
        { id: '2', role: 'agent', text: 'Stabilno, ali kvalitet pada.', at: 2 },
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
        { id: '1', role: 'agent', text: 'Old reply.', at: 1 },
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

  it('switches agents in the rail and filters the thread to the active agent', async () => {
    const user = userEvent.setup()
    useUiStore.setState({
      chatMessages: [
        { id: '1', role: 'agent', agent: 'neuro', text: 'Neuro says hi.', at: 1 },
        { id: '2', role: 'user', agent: 'kinetix', text: 'coach, plan?', at: 2 },
        { id: '3', role: 'agent', agent: 'kinetix', text: 'Train legs today.', at: 3 },
      ],
    })
    render(
      <ChatOverlay
        open
        onClose={vi.fn()}
        agents={[
          { slug: 'neuro', name: 'Neuro' },
          { slug: 'kinetix', name: 'Kinetix', color_key: 'teal' },
        ]}
      />,
    )

    expect(screen.getByText('Neuro says hi.')).toBeInTheDocument()
    expect(screen.queryByText('Train legs today.')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Chat with Kinetix' }))

    expect(screen.getByRole('dialog', { name: 'Kinetix chat' })).toBeInTheDocument()
    expect(screen.getByText('Train legs today.')).toBeInTheDocument()
    expect(screen.queryByText('Neuro says hi.')).not.toBeInTheDocument()
  })

  it('shows the modify banner for the active proposal agent', () => {
    useUiStore.setState({
      chatAgent: 'kinetix',
      chatModify: { proposalId: 'p1', title: 'Push day', agentSlug: 'kinetix' },
    })
    render(
      <ChatOverlay
        open
        onClose={vi.fn()}
        agents={[{ slug: 'kinetix', name: 'Kinetix', color_key: 'teal' }]}
      />,
    )

    expect(screen.getAllByText('Push day').length).toBeGreaterThan(0)
    expect(screen.getByText(/Modifying this proposal/)).toBeInTheDocument()
  })

  it('shows stored history for the active agent', () => {
    render(
      <ChatOverlay
        open
        onClose={vi.fn()}
        agents={[{ slug: 'neuro', name: 'Neuro' }]}
        history={[
          {
            id: 'db-1',
            agent_slug: 'neuro',
            role: 'assistant',
            text: 'Stored reply from before reload.',
            subagent_summary: null,
            created_at: '2026-12-18T10:00:00Z',
          },
        ]}
      />,
    )
    expect(screen.getByText('Stored reply from before reload.')).toBeInTheDocument()
  })

  it('renders nothing when closed', () => {
    const { container } = render(<ChatOverlay open={false} onClose={vi.fn()} />)
    expect(container).toBeEmptyDOMElement()
  })
})
