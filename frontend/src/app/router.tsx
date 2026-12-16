import { createBrowserRouter, Navigate } from 'react-router'
import { AppShell } from '@/components/layout/AppShell'
import { BodyPage } from '@/features/body/BodyPage'
import { DashboardPage } from '@/features/dashboard/DashboardPage'
import { SettingsPage } from '@/features/settings/SettingsPage'

/**
 * Only Overview, Body and Settings routes exist right now; the old /health
 * address leads to Body and every other path to the dashboard.
 */

export const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: <DashboardPage /> },
      { path: 'body', element: <BodyPage /> },
      { path: 'health', element: <Navigate to="/body" replace /> },
      { path: 'settings', element: <SettingsPage /> },
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
])
