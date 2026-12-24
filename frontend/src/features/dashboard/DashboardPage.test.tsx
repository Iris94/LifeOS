import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { DashboardPage } from './DashboardPage'

const NOW = '2026-12-16T00:00:00Z'

function proposal(id: string, patch: object) {
  return {
    id,
    domain: 'finances',
    agent_id: null,
    run_id: null,
    report_id: null,
    kind: 'finance_question',
    title: 'Where does BINGO belong?',
    rationale: '',
    payload: { topic: 'category', type: 'expense', title: 'BINGO', suggestion: 'Groceries' },
    base_template_id: null,
    base_snapshot: null,
    status: 'pending',
    decided_at: null,
    applied_resource_id: null,
    presented_at: null,
    created_at: NOW,
    updated_at: NOW,
    ...patch,
  }
}

const GOAL = {
  id: 'g1',
  title: 'Buy a laptop',
  text: '',
  domain: null,
  target_date: '2026-01-10',
  target_amount_bam: null,
  monthly_saving_bam: null,
  saved_this_month_bam: null,
  finance_note: '',
  status: 'active',
  created_at: NOW,
  updated_at: NOW,
}

const REPORT = {
  id: 'r1',
  domain: 'car',
  agent_id: null,
  agent_name: 'Apex',
  run_id: null,
  title: 'Weekly car review',
  summary: 'Nothing unusual.',
  priority: 2,
  payload: {},
  read_by_neuro_at: null,
  created_at: NOW,
}

const EXERCISE = {
  exercise_id: 'Pushups',
  name: 'Pushups',
  mode: 'reps',
  sets: 3,
  duration_sec: null,
  weight_kg: null,
}
const TEMPLATE = {
  name: 'Upper body',
  environment: 'home',
  color_key: null,
  icon_key: null,
  is_timed: false,
  duration_sec: null,
}

function renderPage(routes: Record<string, unknown> = {}) {
  const posts: { method: string; url: string; body: unknown }[] = []
  const answers: Record<string, unknown> = {
    '/api/finances/overview': {
      month: '2026-12',
      facts: {
        received: 0,
        expected_income: 0,
        spent: 0,
        reserved: 0,
        set_aside: 0,
        available: 0,
        in_hand: 0,
      },
      income: [],
      expenses: [],
      savings_total: 0,
      savings_planned: [],
      monthly: [],
    },
    '/api/dashboard/briefing': {
      agent: 'neuro',
      message: 'No new domain recommendations today.',
      suggestions: [],
      generatedAt: NOW,
    },
    '/api/council/latest': null,
    ...routes,
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init?: RequestInit) => {
      const url = String(input)
      const method = init?.method ?? 'GET'
      if (method !== 'GET') {
        posts.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : null })
      }
      const path = url.split('?')[0]
      const failed = answers[path] === 'error'
      const data = url.includes('/events/seen')
        ? { seen: 1, count: 0 }
        : url.includes('/status')
          ? GOAL
          : path.startsWith('/api/proposals/')
            ? proposal('p1', { status: 'applied' })
            : path in answers
              ? answers[path]
              : []
      return {
        ok: !failed,
        status: failed ? 500 : 200,
        json: async () => data,
      } as unknown as Response
    }),
  )
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return posts
}

afterEach(() => vi.unstubAllGlobals())

describe('DashboardPage', () => {
  it('says so when nothing needs the user', async () => {
    renderPage()
    expect(await screen.findByText(/All clear/)).toBeInTheDocument()
    expect(await screen.findByText('Nothing new to read.')).toBeInTheDocument()
  })

  it('never claims all is clear when a source failed', async () => {
    renderPage({ '/api/goals': 'error' })
    expect(await screen.findByText(/Could not load Goals/)).toBeInTheDocument()
    expect(screen.queryByText(/All clear/)).not.toBeInTheDocument()
  })

  it('answers a finance question in the row', async () => {
    const user = userEvent.setup()
    const posts = renderPage({ '/api/proposals': [proposal('p1', {})] })

    expect(await screen.findByText(/Suggested: Groceries/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Groceries' }))
    await waitFor(() =>
      expect(posts).toContainEqual({
        method: 'POST',
        url: '/api/proposals/p1/accept',
        body: { answer: { category: 'Groceries' } },
      }),
    )
  })

  it('answers a project question in words', async () => {
    const user = userEvent.setup()
    const posts = renderPage({
      '/api/proposals': [
        proposal('p1', {
          domain: 'projects',
          kind: 'project_question',
          title: 'Coffee tracker needs a detail',
          payload: { project_id: 'x', question: 'Who is it for?' },
        }),
      ],
    })
    await user.click(await screen.findByRole('button', { name: 'Answer' }))
    const dialog = within(await screen.findByRole('dialog', { name: /Coffee tracker/ }))
    expect(dialog.getByRole('button', { name: 'Save answer' })).toBeDisabled()
    await user.type(dialog.getByLabelText(/Who is it for/), 'For me')
    await user.click(dialog.getByRole('button', { name: 'Save answer' }))
    await waitFor(() =>
      expect(posts[0]).toEqual({
        method: 'POST',
        url: '/api/proposals/p1/accept',
        body: { answer: { text: 'For me' } },
      }),
    )
  })

  it('shows the text of a new version before it is published', async () => {
    const user = userEvent.setup()
    const posts = renderPage({
      '/api/proposals': [
        proposal('p1', {
          domain: 'projects',
          kind: 'project_document',
          title: 'Coffee tracker: Login',
          payload: { project_id: 'x', document_id: 'd1' },
        }),
      ],
      '/api/projects/documents/d1': {
        id: 'd1',
        project_id: 'x',
        version: 1,
        title: 'Login',
        mode: 'quick',
        status: 'pending',
        content_md: 'Use sessions.',
        path: null,
        created_at: NOW,
      },
    })
    await user.click(await screen.findByRole('button', { name: 'Review' }))
    const dialog = within(await screen.findByRole('dialog', { name: /Coffee tracker/ }))
    expect(await dialog.findByText('Use sessions.')).toBeInTheDocument()
    await user.click(dialog.getByRole('button', { name: 'Accept the version' }))
    await waitFor(() => expect(posts[0]?.url).toBe('/api/proposals/p1/accept'))
  })

  it('shows a workout change before it can be accepted', async () => {
    const user = userEvent.setup()
    const posts = renderPage({
      '/api/proposals': [
        proposal('p1', {
          domain: 'body',
          kind: 'workout_update',
          title: 'Upper body: 10 to 12 reps',
          payload: { ...TEMPLATE, exercises: [{ ...EXERCISE, reps: 12 }] },
          base_snapshot: { ...TEMPLATE, exercises: [{ ...EXERCISE, reps: 10 }] },
        }),
      ],
    })

    await user.click(await screen.findByRole('button', { name: 'Review' }))
    const dialog = within(await screen.findByRole('dialog', { name: /Upper body/ }))
    expect(dialog.getByText(/3 × 10/)).toBeInTheDocument()
    expect(dialog.getByText(/3 × 12/)).toBeInTheDocument()
    await user.click(dialog.getByRole('button', { name: 'Accept' }))
    await waitFor(() => expect(posts[0]?.url).toBe('/api/proposals/p1/accept'))
  })

  const LATE_GOAL = {
    '/api/goals': [GOAL],
    '/api/proposals': [
      proposal('p1', {
        domain: 'goals',
        kind: 'goal_extend',
        title: 'Extend deadline: Buy a laptop',
        payload: { goal_id: 'g1', new_target_date: '2099-01-10' },
      }),
    ],
  }

  it('gives every row the same three places', async () => {
    renderPage({
      ...LATE_GOAL,
      '/api/schedule/notes': [
        {
          id: 'n1',
          text: 'Call the insurance',
          on_date: '2026-01-01',
          done: false,
          created_at: NOW,
          updated_at: NOW,
        },
      ],
    })
    const names = async (title: string) => {
      const row = (await screen.findByText(title)).closest('li')!
      return [...row.querySelectorAll('button, a')].map((element) => element.textContent)
    }
    expect(await names('Buy a laptop')).toEqual(['Completed', 'Move', 'Failed'])
    expect(await names('Call the insurance')).toEqual(['Done', 'Open', 'Delete'])
  })

  it('takes the offered date as the agent proposed it', async () => {
    const user = userEvent.setup()
    const posts = renderPage(LATE_GOAL)

    expect(await screen.findByText(/Suggested: 10 Jan/)).toBeInTheDocument()
    expect(screen.queryByText('Extend deadline: Buy a laptop')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Move' }))
    await user.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(posts[0]?.url).toBe('/api/proposals/p1/accept'))
    expect(posts).toHaveLength(1)
  })

  it('moves a goal to another date and withdraws the offer it replaces', async () => {
    const user = userEvent.setup()
    const posts = renderPage(LATE_GOAL)

    await user.click(await screen.findByRole('button', { name: 'Move' }))
    fireEvent.change(screen.getByLabelText('New target date'), { target: { value: '2099-02-01' } })
    await user.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(posts.map(({ method, url }) => `${method} ${url}`)).toEqual([
        'PATCH /api/goals/g1/status',
        'POST /api/proposals/p1/reject',
      ]),
    )
    expect(posts[0].body).toEqual({ status: 'extended', target_date: '2099-02-01' })
  })

  it('marks a report as seen only when asked', async () => {
    const user = userEvent.setup()
    const posts = renderPage({ '/api/agent-reports': [REPORT] })

    expect(await screen.findByText('Nothing unusual.')).toBeInTheDocument()
    expect(posts).toEqual([])
    await user.click(screen.getByRole('button', { name: 'Mark Weekly car review as seen' }))
    await waitFor(() =>
      expect(posts[0]).toMatchObject({
        url: '/api/dashboard/events/seen',
        body: { report_ids: ['r1'], proposal_ids: [] },
      }),
    )
  })
})
