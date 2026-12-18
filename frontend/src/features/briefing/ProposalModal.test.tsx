import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ProposalModal } from './ProposalModal'
import type { AgentProposal } from './schemas'

function renderQuestion(
  payload: Record<string, unknown>,
  onModify?: (proposal: AgentProposal) => void,
) {
  const proposal = {
    id: 'q1',
    domain: 'finances',
    agent_id: 'finance-agent-1',
    kind: 'finance_question',
    status: 'pending',
    title: 'A finance question',
    rationale: 'Why it asks.',
    payload,
    base_snapshot: null,
    created_at: '2027-03-01T08:00:00Z',
  } as unknown as AgentProposal
  const answers: unknown[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (_input: unknown, init?: RequestInit) => {
      if (init?.method === 'POST') {
        answers.push(JSON.parse(String(init.body)))
        return { ok: true, status: 200, json: async () => ({ ...proposal, status: 'applied' }) }
      }
      return {
        ok: true,
        status: 200,
        json: async () => [{ id: 'c1', type: 'expense', name: 'Groceries' }],
      }
    }),
  )
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ProposalModal proposal={proposal} onClose={() => undefined} onModify={onModify} />
    </QueryClientProvider>,
  )
  return { answers, user: userEvent.setup() }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('ProposalModal finance questions', () => {
  it('saves the suggested category, or one the user picks', async () => {
    const { answers, user } = renderQuestion({
      topic: 'category',
      type: 'expense',
      title: 'Zoo shop',
      suggestion: 'Pets',
    })
    await screen.findByRole('option', { name: 'Groceries' })
    expect(screen.getByLabelText('Category')).toHaveValue('Pets')
    await user.selectOptions(screen.getByLabelText('Category'), 'Groceries')
    await user.click(screen.getByRole('button', { name: 'Save answer' }))
    await waitFor(() => expect(answers).toEqual([{ answer: { category: 'Groceries' } }]))
  })

  it('opens chat with the agent from Modify instead of deciding', async () => {
    const onModify = vi.fn()
    const { user } = renderQuestion(
      { topic: 'category', type: 'expense', title: 'Zoo shop', suggestion: 'Pets' },
      onModify,
    )
    await screen.findByRole('option', { name: 'Groceries' })
    await user.click(screen.getByRole('button', { name: 'Modify with agent' }))
    expect(onModify).toHaveBeenCalledWith(expect.objectContaining({ id: 'q1' }))
  })

  it('never guesses whether an overdue item was paid', async () => {
    const { answers, user } = renderQuestion({ topic: 'overdue', type: 'expense', amount: 60 })
    expect(screen.getByRole('button', { name: 'Save answer' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'I still owe it' }))
    await user.click(screen.getByRole('button', { name: 'Save answer' }))
    await waitFor(() => expect(answers).toEqual([{ answer: { choice: 'owed' } }]))
  })
})
