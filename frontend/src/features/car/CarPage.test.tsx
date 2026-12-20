import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { CarPage } from './CarPage'

interface Call {
  method: string
  url: string
  body: unknown
}

const calls: Call[] = []

function stubFetch(vehiclesList: unknown[] = []) {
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
        return json(
          {
            id: 'v1',
            ...body,
            created_at: '2026-12-18T00:00:00Z',
            updated_at: '2026-12-18T00:00:00Z',
          },
          201,
        )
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
      if (url === '/api/car/vehicles') return json(vehiclesList)
      return json([])
    }),
  )
}

afterEach(() => {
  calls.length = 0
  vi.unstubAllGlobals()
})

function renderPage(vehiclesList: unknown[] = []) {
  stubFetch(vehiclesList)
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <CarPage />
    </QueryClientProvider>,
  )
}

describe('CarPage', () => {
  it('creates a vehicle from the plain form, VIN decode filling the fields', async () => {
    const user = userEvent.setup()
    renderPage()

    await user.click(await screen.findByRole('button', { name: /Add vehicle/ }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Add vehicle' }))

    await user.type(dialog.getByLabelText(/^Make/), 'Volkswagen')
    await user.type(dialog.getByLabelText(/VIN \(chassis number/), 'WVWZZZAUZKW000001')
    await waitFor(() => expect(dialog.getByLabelText(/^Year/)).toHaveValue(2019))

    await user.click(dialog.getByRole('button', { name: 'Add vehicle' }))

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
  })

  it('shows the next big service 60k after the purchase mileage', async () => {
    renderPage([
      {
        id: 'v9',
        make: 'Seat',
        model: 'Ibiza',
        year: 2013,
        body_type: 'hatchback',
        engine: null,
        fuel_type: null,
        transmission: null,
        drivetrain: null,
        vin: 'VSSZZZ6JZDR019510',
        plates: null,
        purchase_date: null,
        registration_expires: null,
        initial_mileage_km: 195000,
        next_service_km: null,
        created_at: '2026-12-20T00:00:00Z',
        updated_at: '2026-12-20T00:00:00Z',
      },
    ])

    expect(await screen.findByText('255,000 km (every 60,000 km)')).toBeInTheDocument()
    expect(screen.getAllByText('195,000 km').length).toBeGreaterThan(0)
  })
})
