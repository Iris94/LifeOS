import { createBrowserRouter, Navigate } from 'react-router'
import { AppShell } from '@/components/layout/AppShell'
import { BodyPage } from '@/features/body/BodyPage'
import { DashboardPage } from '@/features/dashboard/DashboardPage'
import { FinancesPage } from '@/features/finances/FinancesPage'
import { CarPage } from '@/features/car/CarPage'
import { GoalsPage } from '@/features/goals/GoalsPage'
import { HuntPage } from '@/features/hunt/HuntPage'
import { ProjectsPage } from '@/features/projects/ProjectsPage'
import { SchedulePage } from '@/features/schedule/SchedulePage'
import { CouncilPage } from '@/features/council/CouncilPage'
import { SettingsPage } from '@/features/settings/SettingsPage'

/**
 * Overview is the one inbox (actions, events, reports). The old /health
 * address leads to Body; /briefing, /forge and every unknown path lead to
 * the Overview.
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
      { path: 'projects', element: <ProjectsPage /> },
      { path: 'hunt', element: <HuntPage /> },
      { path: 'council', element: <CouncilPage /> },
      { path: 'briefing', element: <Navigate to="/" replace /> },
      { path: 'forge', element: <Navigate to="/" replace /> },
      { path: 'health', element: <Navigate to="/body" replace /> },
      { path: 'settings', element: <SettingsPage /> },
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
])
