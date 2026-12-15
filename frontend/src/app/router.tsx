import type { LucideIcon } from 'lucide-react'
import {
  Bot,
  BriefcaseBusiness,
  CarFront,
  HeartPulse,
  Lightbulb,
  NotebookPen,
  Settings,
  Wallet,
} from 'lucide-react'
import { createBrowserRouter, Navigate } from 'react-router'
import { AppShell } from '@/components/layout/AppShell'
import { EmptyState } from '@/components/widgets/EmptyState'
import { DashboardPage } from '@/features/dashboard/DashboardPage'

interface PlaceholderRouteProps {
  title: string
  phase: number
  icon: LucideIcon
}

function PlaceholderRoute({ title, phase, icon }: PlaceholderRouteProps) {
  return (
    <EmptyState
      icon={icon}
      title={title}
      description={`Coming in Phase ${phase}. This page is a placeholder in Phase 0.`}
    />
  )
}

export const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: <DashboardPage /> },
      {
        path: 'finances',
        element: <PlaceholderRoute title="Finances" phase={2} icon={Wallet} />,
      },
      {
        path: 'health',
        element: <PlaceholderRoute title="Health" phase={4} icon={HeartPulse} />,
      },
      {
        path: 'car',
        element: <PlaceholderRoute title="Car" phase={4} icon={CarFront} />,
      },
      {
        path: 'journal',
        element: <PlaceholderRoute title="Journal" phase={4} icon={NotebookPen} />,
      },
      {
        path: 'projects',
        element: <PlaceholderRoute title="Projects & ideas" phase={5} icon={Lightbulb} />,
      },
      {
        path: 'freelance',
        element: <PlaceholderRoute title="Freelance" phase={6} icon={BriefcaseBusiness} />,
      },
      {
        path: 'agents',
        element: <PlaceholderRoute title="Agents" phase={1} icon={Bot} />,
      },
      {
        path: 'settings',
        element: <PlaceholderRoute title="Settings" phase={1} icon={Settings} />,
      },
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
])
