import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { HuntPage } from './HuntPage'

const HUNT = {
  id: 'h1',
  title: 'Umbraco poslovi',
  description: 'Umbraco developer roles, remote.',
  kind: 'job',
  status: 'active',
  keywords: ['Umbraco'],
  include_domains: [],
  exclude_terms: [],
  geography: 'Remote',
  price_min: null,
  price_max: null,
  price_currency: '',
  max_age_days: 30,
  want_contacts: true,
  schedule_kind: 'weekly',
  interval_days: 7,
  weekday: 0,
  month_day: 15,
  next_due_at: '2026-12-28T23:00:00+00:00',
  last_run_at: null,
  last_run_note: '',
  last_run_failed: false,
  progress_md: '',
  goal_id: null,
  new_count: 1,
  waiting_question_id: null,
  created_at: '2026-12-24T00:00:00+00:00',
  updated_at: '2026-12-24T00:00:00+00:00',
}

const ENTRY = {
  id: 'e1',
  hunt_id: 'h1',
  kind: 'job',
  title: 'Umbraco Developer at Acme',
  org: 'Acme',
  url: 'https://acme.test/jobs/1',
  source_domain: 'acme.test',
  provider: 'exa',
  published_at: '2026-12-20T00:00:00+00:00',
  snippet: 'Acme seeks an Umbraco developer.',
  price_amount: null,
  price_currency: '',
  contact_name: 'Ana Horvat',
  contact_title: 'Head of Engineering',
  contact_email: 'ana@acme.test',
  contact_phone: '',
  contact_url: '',
  first_seen_at: '2026-12-24T00:00:00+00:00',
  last_seen_at: '2026-12-24T00:00:00+00:00',
  seen_count: 1,
  status: 'new',
  created_at: '2026-12-24T00:00:00+00:00',
  updated_at: '2026-12-24T00:00:00+00:00',
}

const EMAIL = {
  id: 'p1',
  domain: 'hunt',
  agent_id: null,
  run_id: null,
  report_id: null,
  kind: 'hunt_outreach',
  title: 'Reusable email',
  rationale: '',
  payload: { hunt_id: 'h1', subject: 'QR članarine', draft: 'Poštovani, pišem vam.' },
  base_template_id: null,
  base_snapshot: null,
  presented_at: null,
  updated_at: '2026-12-24T00:00:00+00:00',
  status: 'applied',
  applied_resource_id: 'e1',
  decided_at: '2026-12-24T00:00:00+00:00',
  created_at: '2026-12-24T00:00:00+00:00',
}

function renderPage(path = '/hunt') {
  const calls: { method: string; url: string; body: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init?: RequestInit) => {
      const url = String(input)
      const method = init?.method ?? 'GET'
      const reply = (data: unknown) =>
        ({ ok: true, status: 200, json: async () => data }) as unknown as Response
      if (method !== 'GET') {
        calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : null })
        if (url.includes('/entries/')) return reply({ ...ENTRY, status: 'dismissed', snippet: '' })
        return reply(HUNT)
      }
      if (url === '/api/hunt') return reply([HUNT])
      if (url.includes('/entries')) return reply([ENTRY])
      if (url.includes('status=applied')) return reply([EMAIL])
      return reply([])
    }),
  )
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter initialEntries={[path]}>
        <HuntPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return { calls, user: userEvent.setup() }
}

afterEach(() => vi.unstubAllGlobals())

describe('HuntPage', () => {
  it('adds a hunt with the weekly cadence preset', async () => {
    const { calls, user } = renderPage()
    await user.click(await screen.findByRole('button', { name: 'Add hunt' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Add hunt' }))
    await user.type(dialog.getByLabelText('Title'), 'Novi hunt')
    await user.type(dialog.getByLabelText('Keywords (comma-separated)'), 'Umbraco, remote')
    await user.click(dialog.getByRole('button', { name: 'Add hunt' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]).toMatchObject({
      method: 'POST',
      url: '/api/hunt',
      body: {
        title: 'Novi hunt',
        keywords: ['Umbraco', 'remote'],
        schedule_kind: 'weekly',
        weekday: 0,
      },
    })
  })

  it('adds a hunt that runs once', async () => {
    const { calls, user } = renderPage()
    await user.click(await screen.findByRole('button', { name: 'Add hunt' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Add hunt' }))
    await user.type(dialog.getByLabelText('Title'), 'Klijenti')
    await user.click(dialog.getByText('Once'))
    await user.click(dialog.getByRole('button', { name: 'Add hunt' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0].body).toMatchObject({ schedule_kind: 'once' })
  })

  it('keeps an accepted email on the hunt', async () => {
    renderPage('/hunt?hunt=h1')
    expect(await screen.findByText('Poštovani, pišem vam.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Copy text' })).toBeInTheDocument()
  })

  it('opens a hunt and shows its results', async () => {
    renderPage('/hunt?hunt=h1')
    expect(await screen.findByText('Umbraco Developer at Acme')).toBeInTheDocument()
    expect(screen.getByText(/ana@acme\.test/)).toBeInTheDocument()
    expect(screen.getByText(/Next run 29 Dec/)).toBeInTheDocument()
  })

  it('dismisses a result in two clicks', async () => {
    const { calls, user } = renderPage('/hunt?hunt=h1')
    await screen.findByText('Umbraco Developer at Acme')
    await user.click(screen.getByRole('button', { name: 'Dismiss' }))
    await user.click(screen.getByRole('button', { name: 'Dismiss?' }))
    await waitFor(() =>
      expect(calls.some((c) => c.url.includes('/entries/e1') && c.method === 'PATCH')).toBe(true),
    )
    const patch = calls.find((c) => c.url.includes('/entries/e1'))
    expect(patch?.body).toMatchObject({ status: 'dismissed' })
  })
})
