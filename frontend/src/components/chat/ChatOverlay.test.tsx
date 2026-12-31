import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useUiStore } from '@/stores/ui-store'
import { ChatOverlay } from './ChatOverlay'

afterEach(() => {
  useUiStore.setState({
    chatOpen: false,
    chatMessages: [],
    chatPending: false,
    chatPhase: null,
    chatAgent: 'neuro',
    activeConversationId: null,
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

  it('keeps thread bubbles unshrinkable so tall messages never clip in the scroll column', () => {
    useUiStore.setState({
      chatMessages: [{ id: '1', role: 'agent', text: 'Dugačak odgovor agenta.', at: 1 }],
    })
    const { container } = render(<ChatOverlay open onClose={vi.fn()} />)

    // Regression: bubbles are flex items in the overflow-y-auto column;
    // without shrink-0 a tall bubble is squeezed to the remaining
    // viewport height and its bottom clips (seen live mid-stream).
    expect(container.querySelector('#chat-message-1')?.className).toContain('shrink-0')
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

  it('shows agents as indicators, not chat targets, with worker bubbles in the Neuro thread', () => {
    useUiStore.setState({
      chatMessages: [
        { id: '1', role: 'agent', agent: 'neuro', text: 'Neuro says hi.', at: 1 },
        { id: '2', role: 'user', agent: 'kinetix', text: 'coach, plan?', at: 2 },
        { id: '3', role: 'agent', agent: 'kinetix', text: 'Train legs today.', at: 3 },
      ],
    })
    const { container } = render(
      <ChatOverlay
        open
        onClose={vi.fn()}
        agents={[
          { slug: 'neuro', name: 'Neuro' },
          { slug: 'kinetix', name: 'Kinetix', color_key: 'teal' },
        ]}
      />,
    )

    // No agent is clickable any more — Neuro is the only chat surface.
    expect(screen.queryByRole('button', { name: 'Chat with Kinetix' })).not.toBeInTheDocument()
    expect(container.querySelector('[data-agent-indicator="kinetix"]')).toBeInTheDocument()
    expect(useUiStore.getState().chatAgent).toBe('neuro')
    // Worker's delegated bubble shows in the main thread, in place.
    expect(screen.getByText('Train legs today.')).toBeInTheDocument()
    expect(screen.getAllByText('Neuro says hi.')).toHaveLength(1)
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
    expect(screen.getAllByText('Stored reply from before reload.')).toHaveLength(1)
  })

  it('drops session segments and twins once DB history for the turn exists', () => {
    const t0 = Date.parse('2026-12-18T10:00:00Z')
    useUiStore.setState({
      chatMessages: [
        {
          id: 's-user',
          role: 'user',
          agent: 'neuro',
          text: 'mami rođendan?',
          at: t0 + 500,
          turnId: 'turn-local',
        },
        {
          id: 's-q',
          role: 'agent',
          agent: 'neuro',
          text: 'Let me check with Summit.',
          at: t0 + 2000,
          turnId: 'db-2',
        },
        {
          id: 'db-2',
          role: 'agent',
          agent: 'neuro',
          text: 'Stored final reply.',
          at: t0 + 3000,
          turnId: 'db-2',
        },
      ],
    })
    render(
      <ChatOverlay
        open
        onClose={vi.fn()}
        agents={[{ slug: 'neuro', name: 'Neuro' }]}
        history={[
          {
            id: 'db-1',
            agent_slug: 'neuro',
            role: 'user',
            text: 'mami rođendan?',
            subagent_summary: null,
            created_at: '2026-12-18T10:00:00Z',
          },
          {
            id: 'db-2',
            agent_slug: 'neuro',
            role: 'assistant',
            text: 'Stored final reply.',
            subagent_summary: 'Goal saved.',
            created_at: '2026-12-18T10:00:01Z',
          },
        ]}
      />,
    )

    // User: DB bubble only. Final: DB bubble only. The stored worker
    // summary is not repeated inside Neuro's bubble any more.
    expect(screen.getAllByText('mami rođendan?')).toHaveLength(1)
    expect(screen.getAllByText('Stored final reply.')).toHaveLength(1)
    expect(screen.queryByText('Goal saved.')).not.toBeInTheDocument()
    expect(screen.queryByText('Let me check with Summit.')).not.toBeInTheDocument()
    const userEl = document.getElementById('chat-message-db-1')
    const finalEl = document.getElementById('chat-message-db-2')
    expect(userEl && finalEl && userEl.compareDocumentPosition(finalEl)).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    )
  })

  it('keeps session segments in order while history has not arrived', () => {
    useUiStore.setState({
      chatMessages: [
        { id: 's-user', role: 'user', agent: 'neuro', text: 'mami rođendan?', at: 1000 },
        {
          id: 's-q',
          role: 'agent',
          agent: 'neuro',
          text: 'Let me check with Summit.',
          at: 2000,
          turnId: 'db-9',
        },
        {
          id: 'db-9',
          role: 'agent',
          agent: 'neuro',
          text: 'Done, goal created.',
          at: 3000,
          turnId: 'db-9',
        },
      ],
    })
    render(<ChatOverlay open onClose={vi.fn()} agents={[{ slug: 'neuro', name: 'Neuro' }]} />)

    const questionEl = document.getElementById('chat-message-s-q')
    const answerEl = document.getElementById('chat-message-db-9')
    expect(questionEl && answerEl && questionEl.compareDocumentPosition(answerEl)).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    )
  })

  it('drops only one of two identical session user messages against one stored twin', () => {
    const t0 = Date.parse('2026-12-18T10:00:00Z')
    useUiStore.setState({
      chatMessages: [
        { id: 's-1', role: 'user', agent: 'neuro', text: 'hi', at: t0 + 1000 },
        { id: 's-2', role: 'user', agent: 'neuro', text: 'hi', at: t0 + 2000 },
      ],
    })
    render(
      <ChatOverlay
        open
        onClose={vi.fn()}
        agents={[{ slug: 'neuro', name: 'Neuro' }]}
        history={[
          {
            id: 'db-1',
            agent_slug: 'neuro',
            role: 'user',
            text: 'hi',
            subagent_summary: null,
            created_at: '2026-12-18T10:00:00Z',
          },
        ]}
      />,
    )

    expect(document.getElementById('chat-message-s-1')).toBeNull()
    expect(document.getElementById('chat-message-s-2')).toBeInTheDocument()
    expect(document.getElementById('chat-message-db-1')).toBeInTheDocument()
  })

  it('shows the streaming phase with the working agent colour', () => {
    useUiStore.setState({
      chatPending: true,
      chatPhase: { agent: 'kinetix', label: 'Contacting Kinetix' },
    })
    const { container } = render(
      <ChatOverlay
        open
        onClose={vi.fn()}
        agents={[
          { slug: 'neuro', name: 'Neuro' },
          { slug: 'kinetix', name: 'Kinetix', color_key: 'teal' },
        ]}
      />,
    )

    // The worker's phase shows once, in the agents panel; the thread
    // only says Neuro is waiting for it.
    expect(screen.getAllByText('Contacting Kinetix')).toHaveLength(1)
    expect(screen.getByText('Waiting for Kinetix…')).toBeInTheDocument()
    expect(screen.queryByText('Neuro is thinking')).not.toBeInTheDocument()
    const dot = [...container.querySelectorAll('span[style]')].find(
      (el) => el.getAttribute('style') === 'background-color: var(--tag-teal);',
    )
    expect(dot).toBeTruthy()
  })

  it('shows the handed-back summary in the thinking card', () => {
    useUiStore.setState({
      chatPending: true,
      chatPhase: {
        agent: 'herald',
        label: 'Herald summarised — Neuro is answering',
        summary: 'Herald je upisao 8. mart u kalendar kao godišnji događaj.',
      },
    })
    render(
      <ChatOverlay
        open
        onClose={vi.fn()}
        agents={[
          { slug: 'neuro', name: 'Neuro' },
          { slug: 'herald', name: 'Herald', color_key: 'violet' },
        ]}
      />,
    )

    // The summary and phase label live only in the agents panel card;
    // the thread card just says Neuro is answering.
    expect(
      screen.getAllByText('Herald je upisao 8. mart u kalendar kao godišnji događaj.'),
    ).toHaveLength(1)
    expect(screen.getAllByText('Herald summarised — Neuro is answering')).toHaveLength(1)
    expect(screen.getByText('Neuro is answering')).toBeInTheDocument()
  })

  it('shows no idle card in the agents panel when nobody is working', () => {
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

    expect(screen.queryByText('Idle')).not.toBeInTheDocument()
  })

  it('lists past chats in history and starts a new one', async () => {
    const user = userEvent.setup()
    const onNewChat = vi.fn()
    const onSelectConversation = vi.fn()
    render(
      <ChatOverlay
        open
        onClose={vi.fn()}
        agents={[{ slug: 'neuro', name: 'Neuro' }]}
        conversations={[
          {
            id: 'c1',
            agent_slug: 'neuro',
            started_at: '2026-12-18T10:00:00Z',
            last_at: '2026-12-18T10:05:00Z',
            message_count: 4,
            preview: 'mami rođendan 20 februara',
          },
        ]}
        activeConversationId="c1"
        onNewChat={onNewChat}
        onSelectConversation={onSelectConversation}
      />,
    )

    await user.click(screen.getByRole('button', { name: 'New chat' }))
    expect(onNewChat).toHaveBeenCalledTimes(1)

    await user.click(screen.getByRole('button', { name: /mami rođendan/ }))
    expect(onSelectConversation).toHaveBeenCalledWith('c1')
  })

  it('renders a pending action card and confirms it', async () => {
    const user = userEvent.setup()
    const fetchMock = vi.fn(async (input: unknown, init?: RequestInit) => {
      void input
      void init
      return {
        ok: true,
        status: 200,
        json: async () => ({
          id: 'a1',
          conversation_id: 'c1',
          agent_slug: 'summit',
          domain: 'goals',
          kind: 'chat_action',
          title: 'Create goal: Mum gift',
          rationale: '',
          payload: {
            items: [
              {
                kind: 'create_goal',
                payload: {
                  title: 'Mum gift',
                  target_date: '2027-08-15',
                  target_amount_bam: '100.00',
                },
              },
            ],
          },
          status: 'applied',
          applied_resource_ids: [],
          decided_at: null,
          created_at: '2026-12-19T10:00:00Z',
        }),
      } as unknown as Response
    })
    vi.stubGlobal('fetch', fetchMock)
    try {
      render(
        <QueryClientProvider client={new QueryClient()}>
          <ChatOverlay
            open
            onClose={vi.fn()}
            agents={[{ slug: 'neuro', name: 'Neuro' }]}
            pendingActions={[
              {
                id: 'a1',
                conversation_id: 'c1',
                agent_slug: 'summit',
                domain: 'goals',
                kind: 'chat_action',
                title: 'Create goal: Mum gift',
                rationale: '',
                payload: {
                  items: [
                    {
                      kind: 'create_goal',
                      payload: {
                        title: 'Mum gift',
                        target_date: '2027-08-15',
                        target_amount_bam: '100.00',
                      },
                    },
                  ],
                },
                status: 'pending',
                applied_resource_ids: [],
                decided_at: null,
                created_at: '2026-12-19T10:00:00Z',
              },
            ]}
          />
        </QueryClientProvider>,
      )

      expect(screen.getByText(/CONFIRMATION NEEDED/)).toBeInTheDocument()
      expect(screen.getAllByText(/Mum gift/)).toHaveLength(2)
      await user.click(screen.getByRole('button', { name: 'Confirm' }))
      await waitFor(() =>
        expect(fetchMock).toHaveBeenCalledWith(
          '/api/chat/actions/a1/confirm',
          expect.objectContaining({ method: 'POST' }),
        ),
      )
    } finally {
      vi.unstubAllGlobals()
    }
  })

  it('renders nothing when closed', () => {
    const { container } = render(<ChatOverlay open={false} onClose={vi.fn()} />)
    expect(container).toBeEmptyDOMElement()
  })
})
