import { createBrowserRouter, Navigate } from 'react-router'
import { AppShell } from '@/components/layout/AppShell'
import { BodyPage } from '@/features/body/BodyPage'
import { DashboardPage } from '@/features/dashboard/DashboardPage'
import { FinancesPage } from '@/features/finances/FinancesPage'
import { BriefingPage } from '@/features/briefing/BriefingPage'
import { CarPage } from '@/features/car/CarPage'
import { GoalsPage } from '@/features/goals/GoalsPage'
import { SchedulePage } from '@/features/schedule/SchedulePage'
import { CouncilPage } from '@/features/council/CouncilPage'
import { SettingsPage } from '@/features/settings/SettingsPage'

/**
 * Overview, Body, Briefing (Neuro events + agent proposals, always
 * last in the nav) and Settings exist right now; the old /health
 * address leads to Body, /forge redirects to Briefing, and every
 * other path to the dashboard.
 */

export const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: <DashboardPage /> },
      { path: 'body', element: <BodyPage /> },
      { path: 'finances', element: <FinancesPage /> },
      { path: 'car', element: <CarPage /> },
      { path: 'goals', element: <GoalsPage /> },
      { path: 'schedule', element: <SchedulePage /> },
      { path: 'council', element: <CouncilPage /> },
      { path: 'briefing', element: <BriefingPage /> },
      { path: 'forge', element: <Navigate to="/briefing" replace /> },
      { path: 'health', element: <Navigate to="/body" replace /> },
      { path: 'settings', element: <SettingsPage /> },
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
])
