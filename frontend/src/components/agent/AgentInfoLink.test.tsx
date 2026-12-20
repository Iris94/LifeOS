import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AgentAvatar } from './AgentAvatar'
import { AgentInfoLink } from './AgentInfoLink'

describe('AgentAvatar (AI core)', () => {
  it('animates the equalizer bars only while speaking', () => {
    const { container, rerender } = render(<AgentAvatar state="speaking" />)

    expect(container.querySelectorAll('.ai-core-bar')).toHaveLength(5)
    expect(container.querySelectorAll('.ai-core-bar.ai-core-bar-active')).toHaveLength(5)

    rerender(<AgentAvatar state="idle" />)

    expect(container.querySelectorAll('.ai-core-bar')).toHaveLength(5)
    expect(container.querySelectorAll('.ai-core-bar.ai-core-bar-active')).toHaveLength(0)
  })

  it('renders the geometric core (outer ticks, hexagon) at 92px', () => {
    const { container } = render(<AgentAvatar />)
    const svg = screen.getByRole('img', { name: 'Neuro' })

    expect(svg).toHaveAttribute('width', '92')
    expect(container.querySelectorAll('line')).toHaveLength(13) // 12 ticks + baseline
    expect(container.querySelector('polygon')).not.toBeNull()
    expect(container.querySelector('.ai-core-ring-outer')).not.toBeNull()
    expect(container.querySelector('.ai-core-ring-inner')).not.toBeNull()
  })
})

describe('AgentInfoLink', () => {
  afterEach(() => vi.useRealTimers())

  it('renders the greeting title, message, core and NEURO chip', () => {
    render(
      <AgentInfoLink
        title="Good night."
        message="You have one call tomorrow at 10:00."
        typewriter={false}
      />,
    )

    expect(screen.queryByText(/INFOLINK/)).not.toBeInTheDocument()
    expect(screen.getByText('NEURO')).toBeInTheDocument()
    expect(screen.getByText('Good night.')).toBeInTheDocument()
    // Screen-reader copy plus the visible transcript render the same text.
    expect(screen.getAllByText('You have one call tomorrow at 10:00.')).toHaveLength(2)
    expect(screen.getByRole('img', { name: 'Neuro' })).toBeInTheDocument()
  })

  it('shows only the core when there is no message', () => {
    render(<AgentInfoLink title="Good night." message="" />)

    expect(screen.getByRole('img', { name: 'Neuro' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Close Neuro message' })).not.toBeInTheDocument()
  })

  it('closes by itself, reopens from the core and then stays open', () => {
    vi.useFakeTimers()
    render(<AgentInfoLink title="Hi." message="First" messageId={1} typewriter={false} />)
    expect(screen.getByRole('button', { name: 'Close Neuro message' })).toBeInTheDocument()

    act(() => vi.advanceTimersByTime(12_000))
    expect(screen.queryByRole('button', { name: 'Close Neuro message' })).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Show Neuro message' }))
    act(() => vi.advanceTimersByTime(60_000))
    expect(screen.getByRole('button', { name: 'Close Neuro message' })).toBeInTheDocument()
  })

  it('opens again when a new message arrives', () => {
    const { rerender } = render(
      <AgentInfoLink title="Hi." message="First" messageId={1} typewriter={false} />,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Close Neuro message' }))
    expect(screen.queryByRole('button', { name: 'Close Neuro message' })).not.toBeInTheDocument()

    rerender(<AgentInfoLink title="Hi." message="Second" messageId={2} typewriter={false} />)
    expect(screen.getAllByText('Second')).toHaveLength(2)
  })

  it('resets expanded state when a new message arrives', () => {
    const long = 'A'.repeat(200)
    const { rerender } = render(
      <AgentInfoLink title="" message={long} messageId={1} typewriter={false} />,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Show all' }))
    expect(screen.getByRole('button', { name: 'Show less' })).toBeInTheDocument()

    rerender(<AgentInfoLink title="" message={'B'.repeat(200)} messageId={2} typewriter={false} />)

    expect(screen.queryByRole('button', { name: 'Show less' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Show all' })).toBeInTheDocument()
  })

  it('auto-closes after typing even while expanded', () => {
    vi.useFakeTimers()
    render(<AgentInfoLink title="" message={'A'.repeat(200)} messageId={1} typewriter={false} />)
    fireEvent.click(screen.getByRole('button', { name: 'Show all' }))
    expect(screen.getByRole('button', { name: 'Close Neuro message' })).toBeInTheDocument()

    act(() => vi.advanceTimersByTime(12_000))

    expect(screen.queryByRole('button', { name: 'Close Neuro message' })).not.toBeInTheDocument()
  })

  it('shows the loader while an answer is awaited, then the answer', () => {
    const { rerender } = render(
      <AgentInfoLink title="" message="Old" messageId={1} pendingId={5} typewriter={false} />,
    )
    expect(screen.getByRole('status')).toHaveTextContent('Thinking')
    expect(screen.queryByText('Old')).not.toBeInTheDocument()

    rerender(<AgentInfoLink title="" message="New" messageId={6} typewriter={false} />)
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(screen.getAllByText('New')).toHaveLength(2)
  })
})
