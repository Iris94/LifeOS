import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { CarPage } from './CarPage'

interface Call {
  method: string
  url: string
  body: unknown
}

const calls: Call[] = []

function stubFetch() {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init?: RequestInit) => {
      const url = String(input)
      const method = init?.method ?? 'GET'
      const body = init?.body ? JSON.parse(String(init.body)) : null
      calls.push({ method, url, body })
      const json = (data: unknown, status = 200) =>
        ({
          ok: status >= 200 && status < 300,
          status,
          json: async () => data,
        }) as unknown as Response

      if (method === 'POST' && url === '/api/car/vehicles') {
        return json({ id: 'v1', ...body, created_at: '2026-12-18T00:00:00Z', updated_at: '2026-12-18T00:00:00Z' }, 201)
      }
      if (url.startsWith('/api/car/catalog/vin/')) {
        return json({
          vin: 'WVWZZZAUZKW000001',
          make: 'Volkswagen',
          model: 'Golf',
          year: 2019,
          body_type: 'hatchback',
          engine: '1.6L 4-cyl',
          fuel_type: 'Diesel',
          transmission: 'Automatic',
          drivetrain: 'FWD',
        })
      }
      if (url === '/api/car/catalog/makes') return json(['Volkswagen'])
      if (url.startsWith('/api/car/catalog/models')) return json(['Golf'])
      if (url === '/api/car/vehicles') return json([])
      return json([])
    }),
  )
}

afterEach(() => {
  calls.length = 0
  vi.unstubAllGlobals()
})

function renderPage() {
  stubFetch()
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <CarPage />
    </QueryClientProvider>,
  )
}

describe('CarPage', () => {
  it('adds a vehicle after a one-off VIN decode fills the summary', async () => {
    const user = userEvent.setup()
    renderPage()

    await user.click(await screen.findByRole('button', { name: /Add vehicle/ }))
    const dialog = await screen.findByRole('dialog', { name: 'Add vehicle' })

    await user.type(screen.getByLabelText(/VIN \(chassis number/), 'WVWZZZAUZKW000001')
    await waitFor(() => expect(screen.getByLabelText(/^Make/)).toHaveValue('Volkswagen'))
    expect(screen.getByLabelText(/^Model/)).toHaveValue('Golf')
    expect(screen.getByLabelText(/Engine/)).toHaveValue('1.6L 4-cyl')

    await user.click(screen.getByRole('button', { name: 'Add vehicle' }))

    await waitFor(() => {
      const post = calls.find((call) => call.method === 'POST')
      expect(post?.body).toMatchObject({
        make: 'Volkswagen',
        model: 'Golf',
        year: 2019,
        body_type: 'hatchback',
        engine: '1.6L 4-cyl',
        fuel_type: 'Diesel',
        vin: 'WVWZZZAUZKW000001',
      })
    })
    await waitFor(() =>
      expect(screen.queryByRole('dialog', { name: 'Add vehicle' })).not.toBeInTheDocument(),
    )
    expect(dialog).not.toBeInTheDocument()
  })
})
