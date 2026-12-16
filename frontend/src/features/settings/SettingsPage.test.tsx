import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useUiStore } from '@/stores/ui-store'
import { SettingsPage } from './SettingsPage'

function LocationProbe() {
  const location = useLocation()
  return <div data-testid="search">{location.search}</div>
}

function renderSettings(initialEntry = '/settings') {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <SettingsPage />
        <LocationProbe />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('SettingsPage theme toggle', () => {
  beforeEach(() => {
    useUiStore.setState({ phaseOverride: null })
    // Panels render their error states when the backend is unreachable;
    // theme toggle behaviour is what these tests assert.
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('writes the override when a phase is picked and clears it with Auto', async () => {
    const user = userEvent.setup()
    renderSettings()

    await user.click(screen.getByRole('button', { name: /night/i }))
    expect(useUiStore.getState().phaseOverride).toBe('night')
    expect(screen.getByRole('button', { name: /night/i })).toHaveAttribute('aria-pressed', 'true')

    await user.click(screen.getByRole('button', { name: /auto/i }))
    expect(useUiStore.getState().phaseOverride).toBeNull()
    expect(screen.getByRole('button', { name: /auto/i })).toHaveAttribute('aria-pressed', 'true')
  })

  it('clears the ?phase= URL parameter when picking here', async () => {
    const user = userEvent.setup()
    renderSettings('/settings?phase=day')

    expect(screen.getByTestId('search')).toHaveTextContent('?phase=day')

    await user.click(screen.getByRole('button', { name: /night/i }))

    expect(screen.getByTestId('search')).toHaveTextContent('')
    expect(useUiStore.getState().phaseOverride).toBe('night')
  })
})
