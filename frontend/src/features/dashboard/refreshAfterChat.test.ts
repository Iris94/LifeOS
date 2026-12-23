import { QueryClient } from '@tanstack/react-query'
import { expect, it } from 'vitest'

import { refreshAfterChat } from './api'

it('asks again for every domain, but not for lists the chat cannot change', () => {
  const client = new QueryClient()
  const changed = [
    ['projects', 'list'],
    ['goals'],
    ['schedule-events'],
    ['car-vehicles'],
    ['chat-actions'],
    ['briefing-proposals'],
  ]
  const kept = [['body-exercises'], ['car-makes'], ['integrations', 'repositories'], ['providers']]
  for (const key of [...changed, ...kept]) client.setQueryData(key, [])
  refreshAfterChat(client)
  const stale = (key: string[]) => client.getQueryState(key)?.isInvalidated
  expect(changed.map(stale)).toEqual(changed.map(() => true))
  expect(kept.map(stale)).toEqual(kept.map(() => false))
})
