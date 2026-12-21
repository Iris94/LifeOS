import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './app/App'
import './styles/index.css'

// Stale-tab recovery: after a deploy, an already-open tab holds the old
// bundle whose lazy chunks (ChartCanvas, charts, background) no longer
// exist under their old hashes. Vite fires vite:preloadError for the
// failed dynamic import — reload once to pick up the new deployment
// instead of showing the router error screen. Guarded against loops.
window.addEventListener('vite:preloadError', () => {
  try {
    const key = 'lifeos-chunk-reload-at'
    const last = Number(window.sessionStorage.getItem(key) ?? 0)
    const now = Date.now()
    if (now - last > 10_000) {
      window.sessionStorage.setItem(key, String(now))
      window.location.reload()
    }
  } catch {
    window.location.reload()
  }
})

async function enableMocks() {
  if (import.meta.env.VITE_USE_MOCKS !== 'true') return
  const { worker } = await import('./mocks/browser')
  // MSW v3 renamed the option from onUnhandledRequest to onUnhandledFrame;
  // 'bypass' keeps the spec intent: unhandled requests hit the network.
  await worker.start({ onUnhandledFrame: 'bypass' })
}

enableMocks().then(() => {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
})
