import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { DataTable } from './DataTable'
import type { DataColumnDef } from './types'

interface Row {
  merchant: string
  category: string
  amount: number
}

const DATA: Row[] = [
  { merchant: 'Bingo', category: 'Groceries', amount: -46.2 },
  { merchant: 'Client payment', category: 'Freelance', amount: 1200 },
]

const COLUMNS: DataColumnDef<Row>[] = [
  { id: 'merchant', accessorKey: 'merchant', header: 'Merchant', meta: { mobile: 'title' } },
  { id: 'category', accessorKey: 'category', header: 'Category', meta: { mobile: 'subtitle' } },
  {
    id: 'amount',
    accessorKey: 'amount',
    header: 'Amount',
    meta: { mobile: 'value', align: 'right' },
    cell: ({ row }) => <span>{row.original.amount}</span>,
  },
]

function stubMatchMedia(isMobile: boolean) {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: isMobile && query.includes('max-width: 767px'),
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  })
}

describe('DataTable responsive rendering', () => {
  it('renders cards instead of a table below the md breakpoint', () => {
    stubMatchMedia(true)
    render(<DataTable columns={COLUMNS} data={DATA} />)

    expect(screen.queryByRole('table')).toBeNull()
    expect(screen.getByText('Bingo')).toBeInTheDocument()
    expect(screen.getByText('Groceries')).toBeInTheDocument()
    expect(screen.getByText('Client payment')).toBeInTheDocument()
  })

  it('renders a table with sortable headers at desktop width', () => {
    stubMatchMedia(false)
    render(<DataTable columns={COLUMNS} data={DATA} />)

    expect(screen.getByRole('table')).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: /Merchant/ })).toBeInTheDocument()
    expect(screen.getByText('Bingo')).toBeInTheDocument()
  })
})
