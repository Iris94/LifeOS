import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AddProviderDialog } from './AddProviderDialog'
import { AgentsPanel } from './AgentsPanel'
import { ProvidersPanel } from './ProvidersPanel'

const PROVIDER = {
  id: '11111111-1111-4111-8111-111111111111',
  name: 'DeepSeek',
  base_url: 'https://api.deepseek.com/v1',
  default_model: 'deepseek-chat',
  is_active: true,
  created_at: '2026-12-16T00:00:00Z',
  updated_at: '2026-12-16T00:00:00Z',
}

const NEURO = {
  id: '22222222-2222-4222-8222-222222222222',
  slug: 'neuro',
  name: 'Neuro',
  role: 'orchestrator',
  md_spec_path: 'agents_specs/neuro.md',
  provider_id: null,
  model_override: null,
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
  return render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>)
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

    renderWithClient(<ProvidersPanel />)

    expect(await screen.findByText('DeepSeek')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Test' }))

    expect(await screen.findByText(/Connected in 42ms/)).toBeInTheDocument()
    expect(fetchCalls(fetchMock).some((call) => call.url.includes('/test'))).toBe(true)
  })
})

describe('AgentsPanel', () => {
  it('assigns the selected provider to the neuro agent via PATCH', async () => {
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

    const select = await screen.findByLabelText(/provider/i)
    await user.selectOptions(select, PROVIDER.id)

    await waitFor(() => {
      const patch = fetchCalls(fetchMock).find((call) => call.method === 'PATCH')
      expect(patch?.body).toEqual({ provider_id: PROVIDER.id })
    })
  })
})

describe('AddProviderDialog', () => {
  it('creates a provider from the modal form and closes on success', async () => {
    const user = userEvent.setup()
    const fetchMock = stubFetch([
      { method: 'POST', pathIncludes: '/api/providers', body: PROVIDER },
    ])

    renderWithClient(<AddProviderDialog />)

    await user.click(screen.getByRole('button', { name: 'Add AI provider' }))
    expect(await screen.findByRole('dialog')).toBeInTheDocument()

    await user.type(screen.getByLabelText(/name/i), 'DeepSeek')
    await user.type(screen.getByLabelText(/base url/i), 'https://api.deepseek.com/v1')
    await user.type(screen.getByLabelText(/api key/i), 'sk-live-secret')
    await user.type(screen.getByLabelText(/default model/i), 'deepseek-chat')
    await user.click(screen.getByRole('button', { name: 'Add provider' }))

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    const post = fetchCalls(fetchMock).find((call) => call.method === 'POST')
    expect(post?.body).toEqual({
      name: 'DeepSeek',
      base_url: 'https://api.deepseek.com/v1',
      api_key: 'sk-live-secret',
      default_model: 'deepseek-chat',
      is_active: true,
    })
  })
})
