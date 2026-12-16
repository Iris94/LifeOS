import { delay, http, HttpResponse } from 'msw'
import dashboardFixture from './fixtures/dashboard.json'

/** Artificial 300-600ms latency so loading skeletons are visible. */
async function mockDelay() {
  await delay(300 + Math.random() * 300)
}

// Only the briefing is mocked. Chat (POST /api/chat) and the Phase 1
// Settings endpoints intentionally have no handler here: with
// onUnhandledFrame: 'bypass' they go to the real backend (Vite proxy in
// dev, VITE_API_URL otherwise).
export const handlers = [
  http.get('/api/dashboard/briefing', async () => {
    await mockDelay()
    return HttpResponse.json(dashboardFixture.briefing)
  }),
]
