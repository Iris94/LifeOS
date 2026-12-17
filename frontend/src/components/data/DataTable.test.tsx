import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createDataTableColumnHelper, DataTable } from './DataTable'

interface Person {
  id: string
  name: string
  age: number
  note: string
  secret: string
}

const PEOPLE: Person[] = [
  { id: '1', name: 'Ada', age: 36, note: 'first', secret: 'hidden-one' },
  { id: '2', name: 'Bo', age: 28, note: 'second', secret: 'hidden-two' },
]

const helper = createDataTableColumnHelper<Person>()
const columns = [
  helper.accessor('name', {
    header: 'Name',
    sortFn: 'alphanumeric',
    meta: { mobile: 'title' },
  }),
  helper.accessor('age', {
    header: 'Age',
    sortFn: 'basic',
    meta: { mobile: 'value', align: 'right' },
  }),
  helper.accessor('note', { header: 'Note', meta: { mobile: 'subtitle' } }),
  helper.accessor('secret', { header: 'Secret', meta: { mobile: 'hidden' } }),
]

function stubMatchMedia(desktop: boolean) {
  vi.stubGlobal(
    'matchMedia',
    vi.fn((query: string) => ({
      matches: desktop,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('DataTable', () => {
  it('renders a sortable table on desktop widths', async () => {
    const user = userEvent.setup()
    stubMatchMedia(true)

    render(<DataTable columns={columns} data={PEOPLE} getRowId={(row) => row.id} />)

    expect(screen.getByRole('table')).toBeInTheDocument()
    const nameHeader = screen.getByRole('columnheader', { name: /Name/ })
    expect(nameHeader).toHaveAttribute('aria-sort', 'none')

    await user.click(screen.getByRole('button', { name: /Age/ }))
    // The first toggle sorts descending (the column's auto direction).
    expect(screen.getByRole('columnheader', { name: /Age/ })).toHaveAttribute(
      'aria-sort',
      'descending',
    )
    const rows = screen.getAllByRole('row')
    expect(rows[1]).toHaveTextContent('Ada')
    expect(rows[2]).toHaveTextContent('Bo')
  })

  it('renders one card per row with column roles on phone widths', () => {
    stubMatchMedia(false)

    render(<DataTable columns={columns} data={PEOPLE} getRowId={(row) => row.id} />)

    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    expect(screen.getByText('Ada')).toBeInTheDocument()
    expect(screen.getByText('36')).toBeInTheDocument()
    expect(screen.getByText('first')).toBeInTheDocument()
    expect(screen.queryByText('hidden-one')).not.toBeInTheDocument()
  })

  it('applies a column style to the cell on desktop and to the card block on phones', () => {
    const styledColumns = [
      helper.accessor('name', {
        header: 'Name',
        meta: {
          mobile: 'title',
          style: () => ({
            backgroundImage:
              'linear-gradient(90deg, rgba(78, 127, 184, 0.15), rgba(78, 127, 184, 0.04))',
          }),
        },
      }),
      helper.accessor('age', {
        header: 'Age',
        meta: {
          mobile: 'value',
          align: 'right',
          style: () => ({
            backgroundImage: 'linear-gradient(90deg, rgb(184, 145, 74), transparent)',
          }),
        },
      }),
    ]

    stubMatchMedia(true)
    const { rerender } = render(
      <DataTable columns={styledColumns} data={PEOPLE} getRowId={(row) => row.id} />,
    )
    expect(screen.getByText('Ada').closest('td')?.getAttribute('style')).toContain(
      'rgba(78, 127, 184, 0.15)',
    )
    expect(screen.getByText('36').closest('td')?.getAttribute('style')).toContain('184, 145, 74')

    stubMatchMedia(false)
    rerender(<DataTable columns={styledColumns} data={PEOPLE} getRowId={(row) => row.id} />)
    expect(screen.getByText('Ada').getAttribute('style')).toContain('rgba(78, 127, 184, 0.15)')
    expect(screen.getByText('36').getAttribute('style')).toContain('184, 145, 74')
  })

  it('shows loading, error and empty states', () => {
    stubMatchMedia(true)
    const { rerender } = render(<DataTable columns={columns} data={[]} loading />)
    expect(screen.getByRole('status')).toBeInTheDocument()

    rerender(<DataTable columns={columns} data={[]} error="Could not load rows." />)
    expect(screen.getByRole('alert')).toHaveTextContent('Could not load rows.')

    rerender(<DataTable columns={columns} data={[]} emptyText="Nothing here yet." />)
    expect(screen.getByText('Nothing here yet.')).toBeInTheDocument()
  })
})
