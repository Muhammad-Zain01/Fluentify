import { createBrowserRouter, replace } from 'react-router'
import AppLayout from '../layouts/AppLayout'
import RouteErrorPage from '../pages/RouteErrorPage'
import NotFoundPage from '../pages/NotFoundPage'
import LoadingPage from '../components/LoadingPage'
import { overviewLoader, practiceLoader, shouldRevalidateSessions } from '../features/sessions/loaders'
import { dashboardLoader } from '../features/dashboard/loaders'
import { vocabularyLoader } from '../features/vocabulary/loaders'
import { personalLoader } from '../features/personal/loaders'
import { memoryLoader, shouldRevalidateMemory } from '../features/memory/loaders'
import { lessonSessionLoader, lessonsLoader, shouldRevalidateLessons } from '../features/lessons/loaders'
import { pageMeta } from './pageMeta'
import { paths } from './paths'

// One shared layout; page chunks load on demand. Add future pages here.
export const routes = [{
  Component: AppLayout,
  ErrorBoundary: RouteErrorPage,
  HydrateFallback: LoadingPage,
  children: [
    { index: true, loader: () => replace(paths.dashboard), Component: LoadingPage },
    { path: paths.dashboard, handle: { meta: pageMeta.dashboard }, loader: dashboardLoader, ErrorBoundary: RouteErrorPage, lazy: async () => ({ Component: (await import('../pages/DashboardPage')).default }) },
    {
      path: paths.sessions, handle: { meta: pageMeta.sessions }, loader: overviewLoader, shouldRevalidate: shouldRevalidateSessions, ErrorBoundary: RouteErrorPage,
      lazy: async () => ({ Component: (await import('../pages/SessionsPage')).default }),
    },
    {
      path: `${paths.sessions}/:sessionId`, handle: { meta: pageMeta.practice }, loader: practiceLoader, ErrorBoundary: RouteErrorPage,
      lazy: async () => ({ Component: (await import('../pages/PracticePage')).default }),
    },
    {
      path: paths.lessons, handle: { meta: pageMeta.lessons }, loader: lessonsLoader, shouldRevalidate: shouldRevalidateLessons, ErrorBoundary: RouteErrorPage,
      lazy: async () => ({ Component: (await import('../pages/LessonsPage')).default }),
    },
    {
      path: `${paths.lessons}/:lessonId/:sessionId`, handle: { meta: pageMeta.lesson }, loader: lessonSessionLoader, ErrorBoundary: RouteErrorPage,
      lazy: async () => ({ Component: (await import('../pages/LessonSessionPage')).default }),
    },
    {
      path: paths.vocabulary, handle: { meta: pageMeta.vocabulary }, loader: vocabularyLoader, ErrorBoundary: RouteErrorPage,
      lazy: async () => ({ Component: (await import('../pages/VocabularyPage')).default }),
    },
    {
      path: paths.personal, handle: { meta: pageMeta.personal }, loader: personalLoader, ErrorBoundary: RouteErrorPage,
      lazy: async () => ({ Component: (await import('../pages/PersonalPage')).default }),
    },
    {
      path: paths.memory, handle: { meta: pageMeta.memory }, loader: memoryLoader, shouldRevalidate: shouldRevalidateMemory, ErrorBoundary: RouteErrorPage,
      lazy: async () => ({ Component: (await import('../pages/MemoryPage')).default }),
    },
    {
      path: paths.settings, handle: { meta: pageMeta.settings }, ErrorBoundary: RouteErrorPage,
      lazy: async () => ({ Component: (await import('../pages/SettingsPage')).default }),
    },
    { path: '*', handle: { meta: pageMeta.notFound }, Component: NotFoundPage },
  ],
}]

export const router = createBrowserRouter(routes)
