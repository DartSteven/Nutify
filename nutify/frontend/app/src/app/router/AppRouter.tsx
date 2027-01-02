/**
 * Approuter.
 *
 * Frontend module used by Nutify React UI flows and state management.
 */

import { useState } from 'react'
import { PageError } from './PageError'
import { Navigate, Outlet, RouterProvider, createBrowserRouter } from 'react-router-dom'

import { DashboardLayout } from '../layouts/DashboardLayout'
import { AuthLayout } from '../layouts/AuthLayout'
import { SetupLayout } from '../layouts/SetupLayout'
import { useAppStore } from '../../store/appStore'
import { PageLoading } from './PageLoading'

// Every page is downloaded when it is opened for the first time.
const pages = {
  HomePage: () => import('../../features/main/HomePage').then((module) => ({ Component: module.HomePage })),
  MultiUpsPage: () => import('../../features/multi_ups/MultiUpsPage').then((module) => ({ Component: module.MultiUpsPage })),
  EnergyPage: () => import('../../features/energy/EnergyPage').then((module) => ({ Component: module.EnergyPage })),
  PowerPage: () => import('../../features/power/PowerPage').then((module) => ({ Component: module.PowerPage })),
  BatteryPage: () => import('../../features/battery/BatteryPage').then((module) => ({ Component: module.BatteryPage })),
  VoltagePage: () => import('../../features/voltage/VoltagePage').then((module) => ({ Component: module.VoltagePage })),
  EventsPage: () => import('../../features/events/EventsPage').then((module) => ({ Component: module.EventsPage })),
  UpsInfoPage: () => import('../../features/ups_info/UpsInfoPage').then((module) => ({ Component: module.UpsInfoPage })),
  UpsCmdPage: () => import('../../features/upscmd/UpsCmdPage').then((module) => ({ Component: module.UpsCmdPage })),
  UpsRwPage: () => import('../../features/upsrw/UpsRwPage').then((module) => ({ Component: module.UpsRwPage })),
  SettingsPage: () => import('../../features/settings/SettingsPage').then((module) => ({ Component: module.SettingsPage })),
  LoginPage: () => import('../../features/auth/LoginPage').then((module) => ({ Component: module.LoginPage })),
  SetupPage: () => import('../../features/auth/SetupPage').then((module) => ({ Component: module.SetupPage })),
  WizardPage: () => import('../../features/setup/WizardPage').then((module) => ({ Component: module.WizardPage })),
  ApiDocsPage: () => import('../../features/api/ApiDocsPage').then((module) => ({ Component: module.ApiDocsPage })),
  ReportsPage: () => import('../../features/reports/ReportsPage').then((module) => ({ Component: module.ReportsPage })),
}

function AuthGuard() {
  const bootstrap = useAppStore((state) => state.bootstrap)

  if (!bootstrap) {
    return null
  }

  const authDisabled = bootstrap.auth.disabled
  const loginConfigured = bootstrap.auth.configured
  const authenticated = bootstrap.auth.authenticated

  if (!authDisabled && !loginConfigured) {
    return <Navigate to="/auth/setup" replace />
  }

  if (!authDisabled && !authenticated) {
    return <Navigate to="/auth/login" replace />
  }

  return <Outlet />
}

function SetupGuard() {
  const bootstrap = useAppStore((state) => state.bootstrap)

  if (!bootstrap) {
    return null
  }

  if (bootstrap.runtime.status !== 'unconfigured') {
    return <Navigate to="/" replace />
  }

  return <Outlet />
}

function buildRouter() {
  return createBrowserRouter([
    {
      errorElement: <PageError />,
      hydrateFallbackElement: <PageLoading />,
      element: <SetupGuard />,
      children: [
        {
          element: <SetupLayout />,
          children: [
            { path: '/nut_config/welcome', element: <Navigate to="/nut_config/setup/wizard" replace /> },
            { path: '/nut_config/setup/wizard', lazy: pages.WizardPage },
            { path: '/nut_config/setup/timezone', element: <Navigate to="/nut_config/setup/wizard" replace /> },
            { path: '/nut_config/setup/timezone_page', element: <Navigate to="/nut_config/setup/wizard" replace /> },
          ],
        },
      ],
    },
    {
      errorElement: <PageError />,
      hydrateFallbackElement: <PageLoading />,
      element: <AuthLayout />,
      children: [
        { path: '/auth/login', lazy: pages.LoginPage },
        { path: '/auth/setup', lazy: pages.SetupPage },
      ],
    },
    {
      errorElement: <PageError />,
      hydrateFallbackElement: <PageLoading />,
      element: <AuthGuard />,
      children: [
        {
          element: <DashboardLayout />,
          children: [
            { path: '/', lazy: pages.HomePage },
            { path: '/index', lazy: pages.HomePage },
            { path: '/websocket-test', lazy: pages.HomePage },
            { path: '/multi-ups', lazy: pages.MultiUpsPage },
            { path: '/energy', lazy: pages.EnergyPage },
            { path: '/power', lazy: pages.PowerPage },
            { path: '/battery', lazy: pages.BatteryPage },
            { path: '/voltage', lazy: pages.VoltagePage },
            { path: '/events', lazy: pages.EventsPage },
            { path: '/events/view', lazy: pages.EventsPage },
            { path: '/ups_info', lazy: pages.UpsInfoPage },
            { path: '/upscmd', lazy: pages.UpsCmdPage },
            { path: '/upsrw', lazy: pages.UpsRwPage },
            { path: '/upsrw/preview', lazy: pages.UpsRwPage },
            { path: '/settings', lazy: pages.SettingsPage },
            { path: '/settings/system', lazy: pages.SettingsPage },
            { path: '/settings/advanced', lazy: pages.SettingsPage },
            { path: '/settings/backup', lazy: pages.SettingsPage },
            { path: '/options', lazy: pages.SettingsPage },
            { path: '/options/database', lazy: pages.SettingsPage },
            { path: '/options/logs', lazy: pages.SettingsPage },
            { path: '/options/scripts', lazy: pages.SettingsPage },
            { path: '/options/system', lazy: pages.SettingsPage },
            { path: '/auth/admin', element: <Navigate to="/settings?view=system&tab=admin" replace /> },
            { path: '/api', lazy: pages.ApiDocsPage },
            { path: '/reports', lazy: pages.ReportsPage },
            { path: '/reports/new', lazy: pages.ReportsPage },
            { path: '/reports/generate', lazy: pages.ReportsPage },
            { path: '/reports/edit/:scheduleId', lazy: pages.ReportsPage },
          ],
        },
      ],
    },
    { path: '*', element: <Navigate to="/" replace /> },
  ])
}

export function AppRouter() {
  const [router] = useState(buildRouter)

  return <RouterProvider router={router} />
}
