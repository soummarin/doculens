import { lazy } from 'react'
import { createRoutesFromElements, Navigate, Route } from 'react-router-dom'
import { Crashed } from '@/components/Crashed'
import { Shell } from '@/components/layout/Shell'
import { DashboardPage } from '@/pages/DashboardPage'
import { DocumentsPage } from '@/pages/DocumentsPage'
import { ExportsPage } from '@/pages/ExportsPage'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { ReviewQueuePage } from '@/pages/ReviewQueuePage'
import { ReviewWorkspacePage } from '@/pages/ReviewWorkspacePage'
import { SettingsPage } from '@/pages/SettingsPage'
import { UploadPage } from '@/pages/UploadPage'

const AnalyticsPage = lazy(() => import('@/pages/AnalyticsPage'))

export const routes = createRoutesFromElements(
  <Route element={<Shell />} errorElement={<Crashed />}>
    <Route index element={<DashboardPage />} />
    <Route path="documents" element={<DocumentsPage />} />
    <Route path="upload" element={<UploadPage />} />
    <Route path="review" element={<ReviewQueuePage />} />
    <Route path="review/:id" element={<ReviewWorkspacePage />} />
    <Route path="analytics" element={<AnalyticsPage />} />
    <Route path="exports" element={<ExportsPage />} />
    <Route path="settings" element={<Navigate to="/settings/general" replace />} />
    <Route path="settings/:section" element={<SettingsPage />} />
    <Route path="*" element={<NotFoundPage />} />
  </Route>,
)
