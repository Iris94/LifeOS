import { delay, http, HttpResponse } from 'msw'
import dashboardFixture from './fixtures/dashboard.json'

/** Artificial 300-600ms latency so loading skeletons are visible (spec 11.1). */
async function mockDelay() {
  await delay(300 + Math.random() * 300)
}

export const handlers = [
  http.get('/api/dashboard/summary', async () => {
    await mockDelay()
    return HttpResponse.json(dashboardFixture.summary)
  }),

  http.get('/api/dashboard/briefing', async () => {
    await mockDelay()
    return HttpResponse.json(dashboardFixture.briefing)
  }),

  http.get('/api/transactions', async ({ request }) => {
    await mockDelay()
    const limitParam = new URL(request.url).searchParams.get('limit')
    const limit = limitParam ? Number.parseInt(limitParam, 10) : undefined
    const transactions = dashboardFixture.transactions
    return HttpResponse.json(
      Number.isNaN(limit) || limit === undefined ? transactions : transactions.slice(0, limit),
    )
  }),

  http.post('/api/chat', async () => {
    await mockDelay()
    return HttpResponse.json(dashboardFixture.chatReply)
  }),
]
