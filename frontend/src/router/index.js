import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

// --- admin routes ---
import { adminRoutes } from '@/views/admin/routes'
// --- end admin routes ---

const APP_NAME = 'QuickQ'

const routes = [
  {
    path: '/',
    name: 'landing',
    component: () => import('@/views/LandingView.vue'),
    meta: { title: 'Agentic RAG chatbots for your docs', public: true },
  },
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { guestOnly: true, title: 'Sign in' },
  },
  {
    path: '/register',
    name: 'register',
    component: () => import('@/views/RegisterView.vue'),
    meta: { guestOnly: true, title: 'Create account' },
  },
  {
    path: '/dashboard',
    component: () => import('@/layouts/AppLayout.vue'),
    meta: { requiresAuth: true },
    children: [
      {
        path: '',
        name: 'dashboard',
        component: () => import('@/views/DashboardView.vue'),
        meta: { title: 'Chatbots', breadcrumb: [{ label: 'Chatbots' }] },
      },
      {
        path: 'chatbots/:id/:tab?',
        name: 'chatbot-detail',
        component: () => import('@/views/ChatbotDetailView.vue'),
        meta: { title: 'Chatbot' },
      },
    ],
  },
  {
    path: '/chat/:id',
    name: 'chat-widget',
    component: () => import('@/views/ChatView.vue'),
    meta: { standalone: true, public: true, title: 'Chat' },
  },
  ...adminRoutes,
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/views/NotFoundView.vue'),
    meta: { public: true, title: 'Page not found' },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior(to, from, saved) {
    if (saved) return saved
    if (to.hash) return { el: to.hash, behavior: 'smooth', top: 72 }
    if (to.name === from.name && to.params.id === from.params.id) return false
    return { top: 0 }
  },
})

router.beforeEach(async (to) => {
  const authStore = useAuthStore()

  if (authStore.accessToken && !authStore.user) {
    await authStore.fetchMe()
  }

  const needsAuth = to.matched.some((r) => r.meta.requiresAuth)
  const needsAdmin = to.matched.some((r) => r.meta.requiresAdmin)

  if (needsAuth && !authStore.isAuthenticated) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (needsAdmin && !authStore.isAdmin) {
    return { name: 'dashboard' }
  }
  if (to.meta.guestOnly && authStore.isAuthenticated) {
    return { name: 'dashboard' }
  }
  return true
})

router.afterEach((to) => {
  const title = [...to.matched].reverse().find((r) => r.meta?.title)?.meta.title
  document.title = title ? `${title} · ${APP_NAME}` : APP_NAME
})

export default router
