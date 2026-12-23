import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { CHAT_IDLE_MS, shownConversationId, useUiStore } from './ui-store'

const state = () => useUiStore.getState()

beforeEach(() => {
  vi.useFakeTimers()
  state().setChatOpen(false)
  state().openConversation(null)
})
afterEach(() => vi.useRealTimers())

describe('which conversation the chat opens', () => {
  it('resumes the conversation of the same session', () => {
    state().setActiveConversationId('c1')
    vi.advanceTimersByTime(CHAT_IDLE_MS - 1)
    state().setChatOpen(true)
    expect(state().activeConversationId).toBe('c1')
  })

  it('starts a new one after a long pause', () => {
    state().setActiveConversationId('c1')
    state().appendChatMessage('user', 'hello')
    vi.advanceTimersByTime(CHAT_IDLE_MS + 1)
    state().setChatOpen(true)
    expect(state().activeConversationId).toBeNull()
    expect(state().chatMessages).toEqual([])
  })

  it('never reopens an event chat and keeps the ordinary one', () => {
    state().setActiveConversationId('c1')
    state().startEventChat({ modify: { proposalId: 'p1', title: 'Push day', agentSlug: 'kinetix' } })
    state().appendChatMessage('user', 'fewer sets')
    expect(shownConversationId(state())).not.toBe('c1')

    // Focusing the composer asks to open again; the event must survive it.
    state().setChatOpen(true)
    expect(state().chatModify?.proposalId).toBe('p1')

    state().setChatOpen(false)
    state().setChatOpen(true)
    expect(state().chatModify).toBeNull()
    expect(state().chatMessages).toEqual([])
    expect(shownConversationId(state())).toBe('c1')
  })
})
