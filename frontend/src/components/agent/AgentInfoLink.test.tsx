import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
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
  it('renders the greeting title, message, core and name caption in one wrapper', () => {
    render(
      <AgentInfoLink
        title="Good night."
        message="You have one call tomorrow at 10:00."
        typewriter={false}
      />,
    )

    expect(screen.queryByText(/INFOLINK/)).not.toBeInTheDocument()
    expect(screen.getByText('Neuro')).toBeInTheDocument()
    expect(screen.getByText('Good night.')).toBeInTheDocument()
    // Screen-reader copy plus the visible transcript render the same text.
    expect(screen.getAllByText('You have one call tomorrow at 10:00.')).toHaveLength(2)
    expect(screen.getByRole('img', { name: 'Neuro' })).toBeInTheDocument()
  })
})
