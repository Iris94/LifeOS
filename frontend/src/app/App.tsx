import { RouterProvider } from 'react-router'
import { AuthGate } from '@/features/auth/AuthGate'
import { Providers } from './providers'
import { router } from './router'

export function App() {
  return (
    <Providers>
      <AuthGate>
        <RouterProvider router={router} />
      </AuthGate>
    </Providers>
  )
}
