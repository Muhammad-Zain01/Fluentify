import { createBrowserRouter, replace } from 'react-router'
import AppLayout from '../layouts/AppLayout'
import RouteErrorPage from '../pages/RouteErrorPage'
import NotFoundPage from '../pages/NotFoundPage'
import LoadingPage from '../components/LoadingPage'
import { dashboardLoader, overviewLoader, practiceLoader, shouldRevalidateSessions } from '../features/sessions/loaders'
import { vocabularyLoader } from '../features/vocabulary/loaders'
import { personalLoader } from '../features/personal/loaders'
import { memoryLoader, shouldRevalidateMemory } from '../features/memory/loaders'
import { paths } from './paths'

// One shared layout; page chunks load on demand. Add future pages here.
export const routes = [{
  Component: AppLayout,
  ErrorBoundary: RouteErrorPage,
  HydrateFallback: LoadingPage,
  children: [
    { index: true, loader: () => replace(paths.dashboard), Component: LoadingPage },
    { path: paths.dashboard, loader: dashboardLoader, ErrorBoundary: RouteErrorPage, lazy: async () => ({ Component: (await import('../pages/DashboardPage')).default }) },
    {
      path: paths.sessions, loader: overviewLoader, shouldRevalidate: shouldRevalidateSessions, ErrorBoundary: RouteErrorPage,
      lazy: async () => ({ Component: (await import('../pages/SessionsPage')).default }),
    },
    {
      path: `${paths.sessions}/:sessionId`, loader: practiceLoader, ErrorBoundary: RouteErrorPage,
      lazy: async () => ({ Component: (await import('../pages/PracticePage')).default }),
    },
    {
      path: paths.vocabulary, loader: vocabularyLoader, ErrorBoundary: RouteErrorPage,
      lazy: async () => ({ Component: (await import('../pages/VocabularyPage')).default }),
    },
    {
      path: paths.personal, loader: personalLoader, ErrorBoundary: RouteErrorPage,
      lazy: async () => ({ Component: (await import('../pages/PersonalPage')).default }),
    },
    {
      path: paths.memory, loader: memoryLoader, shouldRevalidate: shouldRevalidateMemory, ErrorBoundary: RouteErrorPage,
      lazy: async () => ({ Component: (await import('../pages/MemoryPage')).default }),
    },
    {
      path: paths.settings, ErrorBoundary: RouteErrorPage,
      lazy: async () => ({ Component: (await import('../pages/SettingsPage')).default }),
    },
    { path: '*', Component: NotFoundPage },
  ],
}]

export const router = createBrowserRouter(routes)
