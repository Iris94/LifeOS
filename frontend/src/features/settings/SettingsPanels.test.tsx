import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router'
import { AgentsPanel } from './AgentsPanel'
import { SettingsPage } from './SettingsPage'

const PROVIDER = {
  id: '11111111-1111-4111-8111-111111111111',
  name: 'DeepSeek',
  base_url: 'https://api.deepseek.com/v1',
  default_model: 'deepseek-chat',
  is_active: true,
  created_at: '2026-12-16T00:00:00Z',
  updated_at: '2026-12-16T00:00:00Z',
}

const DOMAINS = [
  { key: 'body', label: 'Body' },
  { key: 'goals', label: 'Goals' },
  { key: 'finances', label: 'Finances' },
  { key: 'car', label: 'Car' },
]

const NEURO = {
  id: '22222222-2222-4222-8222-222222222222',
  slug: 'neuro',
  name: 'Neuro',
  role: 'orchestrator',
  domain: null,
  instructions: null,
  md_spec_path: 'agents_specs/neuro.md',
  provider_id: null,
  model_override: null,
  color_key: null,
  allowed_tools: [] as string[],
  cron_schedule: null,
  is_active: true,
  created_at: '2026-12-16T00:00:00Z',
  updated_at: '2026-12-16T00:00:00Z',
}

interface FetchRoute {
  method: string
  pathIncludes: string
  body: unknown
}

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response
}

function stubFetch(routes: FetchRoute[]) {
  // Every Settings render asks for the domain list now.
  routes = [{ method: 'GET', pathIncludes: '/api/domains', body: DOMAINS }, ...routes]
  const fetchMock = vi.fn(async (input: unknown, init?: RequestInit) => {
    const url =
      typeof input === 'string'
        ? input
        : input instanceof URL
          ? input.toString()
          : ((input as Request)?.url ?? '')
    const method = init?.method ?? 'GET'
    const route = routes.find((r) => r.method === method && url.includes(r.pathIncludes))
    if (!route) {
      return jsonResponse({ detail: 'not mocked' }, 404)
    }
    return jsonResponse(route.body)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function renderWithClient(ui: React.ReactNode) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  )
}

function fetchCalls(fetchMock: ReturnType<typeof stubFetch>) {
  return fetchMock.mock.calls.map(([input, init]) => ({
    url: String(input),
    method: init?.method ?? 'GET',
    body: init?.body ? JSON.parse(String(init.body)) : undefined,
  }))
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('ProvidersPanel', () => {
  it('lists providers and shows a successful Test Connection result', async () => {
    const user = userEvent.setup()
    const fetchMock = stubFetch([
      { method: 'GET', pathIncludes: '/api/providers', body: [PROVIDER] },
      {
        method: 'POST',
        pathIncludes: '/test',
        body: {
          ok: true,
          provider_id: PROVIDER.id,
          model: 'deepseek-chat',
          latency_ms: 42,
          error: null,
        },
      },
    ])

    renderWithClient(<SettingsPage />)

    expect(await screen.findByText('DeepSeek')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Test' }))

    expect(await screen.findByText(/Connected in 42ms/)).toBeInTheDocument()
    expect(fetchCalls(fetchMock).some((call) => call.url.includes('/test'))).toBe(true)
  })
})

describe('AgentsPanel', () => {
  it('assigns the selected provider to the neuro agent via the edit form', async () => {
    const user = userEvent.setup()
    const fetchMock = stubFetch([
      { method: 'GET', pathIncludes: '/api/agents', body: [NEURO] },
      { method: 'GET', pathIncludes: '/api/providers', body: [PROVIDER] },
      {
        method: 'PATCH',
        pathIncludes: '/api/agents/neuro',
        body: { ...NEURO, provider_id: PROVIDER.id },
      },
    ])

    renderWithClient(<AgentsPanel />)

    await user.click(await screen.findByRole('button', { name: 'Edit Neuro' }))
    const form = within(screen.getByRole('form', { name: 'Edit Neuro' }))
    await user.selectOptions(form.getByLabelText(/provider/i), PROVIDER.id)
    await user.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => {
      const patch = fetchCalls(fetchMock).find((call) => call.method === 'PATCH')
      expect(patch?.body).toEqual({
        name: 'Neuro',
        provider_id: PROVIDER.id,
        model_override: null,
      })
    })
  })

  it('shows no delete button for Neuro, and deletes a worker agent in two clicks', async () => {
    const user = userEvent.setup()
    const worker = {
      ...NEURO,
      id: '33333333-3333-4333-8333-333333333333',
      slug: 'body-coach',
      name: 'Body Coach',
      role: 'worker',
      domain: 'body',
      instructions: 'You coach training and food.',
      md_spec_path: null,
    }
    const fetchMock = stubFetch([
      { method: 'GET', pathIncludes: '/api/agents', body: [NEURO, worker] },
      { method: 'GET', pathIncludes: '/api/providers', body: [PROVIDER] },
      { method: 'DELETE', pathIncludes: '/api/agents/body-coach', body: {} },
    ])

    renderWithClient(<AgentsPanel />)

    expect(await screen.findByText('Body Coach')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Delete Neuro' })).not.toBeInTheDocument()

    const deleteButton = screen.getByRole('button', { name: 'Delete Body Coach' })
    await user.click(deleteButton)
    expect(
      screen.getByRole('button', { name: 'Delete agent and its reports?' }),
    ).toBeInTheDocument()
    expect(fetchCalls(fetchMock).some((call) => call.method === 'DELETE')).toBe(false)

    await user.click(screen.getByRole('button', { name: 'Delete agent and its reports?' }))
    await waitFor(() => {
      expect(fetchCalls(fetchMock).some((call) => call.method === 'DELETE')).toBe(true)
    })
  })

  it('lists Neuro first with the gold card wash', async () => {
    const worker = {
      ...NEURO,
      id: '33333333-3333-4333-8333-333333333333',
      slug: 'body-coach',
      name: 'Body Coach',
      role: 'worker',
      domain: 'body',
      instructions: 'You coach training and food.',
      md_spec_path: null,
    }
    stubFetch([
      { method: 'GET', pathIncludes: '/api/agents', body: [worker, NEURO] },
      { method: 'GET', pathIncludes: '/api/providers', body: [] },
    ])

    renderWithClient(<AgentsPanel />)

    expect(await screen.findByText('Body Coach')).toBeInTheDocument()
    const editButtons = screen.getAllByRole('button', { name: /^Edit / })
    expect(editButtons[0]).toHaveAccessibleName('Edit Neuro')

    const neuroCard = screen.getByText('Neuro').closest('[style]')
    expect(neuroCard?.getAttribute('style')).toContain('var(--gold)')
  })
})

describe('ProviderForm', () => {
  it('saves a provider from the modal, then tests its connection', async () => {
    const user = userEvent.setup()
    const fetchMock = stubFetch([
      {
        method: 'POST',
        pathIncludes: '/test',
        body: {
          ok: true,
          provider_id: PROVIDER.id,
          model: 'deepseek-chat',
          latency_ms: 57,
          error: null,
        },
      },
      { method: 'POST', pathIncludes: '/api/providers', body: PROVIDER },
      { method: 'GET', pathIncludes: '/api/providers', body: [PROVIDER] },
      { method: 'GET', pathIncludes: '/api/agents', body: [] },
    ])

    renderWithClient(<SettingsPage />)

    await user.click(screen.getByRole('button', { name: 'Add provider' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Add provider' }))
    const form = within(dialog.getByRole('form', { name: 'Add provider' }))
    const submit = dialog.getByRole('button', { name: 'Add provider' })
    expect(submit).toBeDisabled()

    await user.click(form.getByLabelText('Name'))
    await user.paste('DeepSeek')
    await user.click(form.getByLabelText('Base URL'))
    await user.paste('https://api.deepseek.com/v1')
    await user.click(form.getByLabelText('API key'))
    await user.paste('sk-live-secret')
    await user.click(form.getByLabelText('Default model'))
    await user.paste('deepseek-chat')
    await user.click(submit)

    expect(await screen.findByText(/Connected in 57ms/)).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())

    const posts = fetchCalls(fetchMock).filter((call) => call.method === 'POST')
    expect(posts.map((call) => call.url)).toEqual([
      '/api/providers',
      `/api/providers/${PROVIDER.id}/test`,
    ])
    expect(posts[0].body).toEqual({
      name: 'DeepSeek',
      base_url: 'https://api.deepseek.com/v1',
      api_key: 'sk-live-secret',
      default_model: 'deepseek-chat',
      is_active: true,
    })
  })
})

describe('editing a provider', () => {
  it('edits in the modal, keeps the stored key when it is left empty and tests again', async () => {
    const user = userEvent.setup()
    const fetchMock = stubFetch([
      {
        method: 'POST',
        pathIncludes: '/test',
        body: {
          ok: false,
          provider_id: PROVIDER.id,
          model: 'other-model',
          latency_ms: null,
          error: "Model 'other-model' did not answer in time.",
        },
      },
      { method: 'PATCH', pathIncludes: '/api/providers/', body: PROVIDER },
      { method: 'GET', pathIncludes: '/api/providers', body: [PROVIDER] },
      { method: 'GET', pathIncludes: '/api/agents', body: [] },
    ])

    renderWithClient(<SettingsPage />)
    await user.click(await screen.findByRole('button', { name: 'Edit DeepSeek' }))

    const form = within(screen.getByRole('form', { name: 'Edit DeepSeek' }))
    expect(form.getByLabelText('API key')).toHaveValue('')
    await user.clear(form.getByLabelText('Default model'))
    await user.click(form.getByLabelText('Default model'))
    await user.paste('other-model')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(await screen.findByText(/did not answer in time/)).toBeInTheDocument()
    expect(screen.queryByRole('form', { name: 'Edit DeepSeek' })).not.toBeInTheDocument()
    const patch = fetchCalls(fetchMock).find((call) => call.method === 'PATCH')
    expect(patch?.body).toEqual({
      name: 'DeepSeek',
      base_url: 'https://api.deepseek.com/v1',
      default_model: 'other-model',
    })
  })
})

describe('deleting a provider', () => {
  it('asks twice before the DELETE goes out', async () => {
    const user = userEvent.setup()
    const fetchMock = stubFetch([
      { method: 'GET', pathIncludes: '/api/providers', body: [PROVIDER] },
      { method: 'GET', pathIncludes: '/api/agents', body: [] },
      { method: 'DELETE', pathIncludes: `/api/providers/${PROVIDER.id}`, body: {} },
    ])

    renderWithClient(<SettingsPage />)

    await user.click(await screen.findByRole('button', { name: 'Delete DeepSeek' }))
    expect(screen.getByRole('button', { name: 'Delete provider?' })).toBeInTheDocument()
    expect(fetchCalls(fetchMock).some((call) => call.method === 'DELETE')).toBe(false)

    await user.click(screen.getByRole('button', { name: 'Delete provider?' }))
    await waitFor(() => {
      expect(fetchCalls(fetchMock).some((call) => call.method === 'DELETE')).toBe(true)
    })
  })
})

describe('AgentForm', () => {
  it('creates an agent whose instructions come from a loaded .md file', async () => {
    const user = userEvent.setup()
    const created = {
      ...NEURO,
      id: '44444444-4444-4444-8444-444444444444',
      slug: 'body-coach',
      name: 'Body Coach',
      role: 'worker',
      domain: 'body',
      instructions: '# Body Coach\nTrain hard.',
      md_spec_path: null,
      color_key: 'blue',
    }
    const fetchMock = stubFetch([
      { method: 'POST', pathIncludes: '/api/agents', body: created },
      { method: 'GET', pathIncludes: '/api/providers', body: [] },
      { method: 'GET', pathIncludes: '/api/agents', body: [] },
    ])

    renderWithClient(<SettingsPage />)

    await user.click(screen.getByRole('button', { name: 'Add agent' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Add agent' }))
    const form = within(dialog.getByRole('form', { name: 'Add agent' }))
    await user.click(form.getByLabelText('Name'))
    await user.paste('Body Coach')

    const domain = await form.findByLabelText('Domain')
    await waitFor(() => expect(domain).toHaveValue('body'))

    const file = new File(['# Body Coach\nTrain hard.'], 'coach.md', {
      type: 'text/markdown',
    })
    fireEvent.change(form.getByLabelText(/Markdown file/), { target: { files: [file] } })
    await waitFor(() =>
      expect(form.getByLabelText('Instructions')).toHaveValue('# Body Coach\nTrain hard.'),
    )

    await user.click(form.getByRole('button', { name: 'Steel' }))
    await user.click(dialog.getByRole('button', { name: 'Add agent' }))

    await waitFor(() => {
      const post = fetchCalls(fetchMock).find(
        (call) => call.method === 'POST' && call.url === '/api/agents',
      )
      expect(post?.body).toEqual({
        name: 'Body Coach',
        domain: 'body',
        instructions: '# Body Coach\nTrain hard.',
        provider_id: null,
        model_override: null,
        color_key: 'blue',
      })
    })
    await waitFor(() =>
      expect(screen.queryByRole('form', { name: 'Add agent' })).not.toBeInTheDocument(),
    )
  })
})

describe('ImportForm', () => {
  it('imports a pasted conversation and reports the created proposals', async () => {
    const user = userEvent.setup()
    const fetchMock = stubFetch([
      {
        method: 'POST',
        pathIncludes: '/api/import/conversation',
        body: { items: 3, proposals_created: 2, memory_notes: 1, dropped: 1 },
      },
      { method: 'GET', pathIncludes: '/api/providers', body: [] },
      { method: 'GET', pathIncludes: '/api/agents', body: [] },
    ])

    renderWithClient(<SettingsPage />)

    await user.click(screen.getByRole('button', { name: 'Import conversation' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Import conversation' }))
    const form = within(dialog.getByRole('form', { name: 'Import conversation' }))
    await user.click(form.getByLabelText(/Source label/))
    await user.paste('Gemini chat')
    await user.click(form.getByLabelText(/Conversation/))
    await user.paste('Trening plan: bench press 3x8, squat svaki drugi dan.')

    await user.click(dialog.getByRole('button', { name: 'Import' }))

    await waitFor(() =>
      expect(screen.getByText(/Created 2 proposals on the Overview/)).toBeInTheDocument(),
    )
    expect(screen.getByText(/1 dropped as duplicates or invalid/)).toBeInTheDocument()
    const post = fetchCalls(fetchMock).find(
      (call) => call.method === 'POST' && call.url.startsWith('/api/import/conversation'),
    )
    expect(post?.body).toEqual({
      text: 'Trening plan: bench press 3x8, squat svaki drugi dan.',
      source: 'Gemini chat',
    })
  })
})
