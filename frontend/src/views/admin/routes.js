// Admin console routes. Mounted under /admin; children inherit the parent
// meta (vue-router merges `to.meta` across matched records), so the global
// guard sees requiresAuth + requiresAdmin on every admin page.
export const adminRoutes = [
  {
    path: '/admin',
    component: () => import('@/layouts/AdminLayout.vue'),
    meta: { requiresAuth: true, requiresAdmin: true, layout: 'admin' },
    children: [
      { path: '', name: 'admin-overview', component: () => import('@/views/admin/AdminOverviewView.vue'), meta: { title: 'Admin · Overview', crumb: 'Overview' } },
      { path: 'users', name: 'admin-users', component: () => import('@/views/admin/AdminUsersView.vue'), meta: { title: 'Admin · Users', crumb: 'Users' } },
      { path: 'chatbots', name: 'admin-chatbots', component: () => import('@/views/admin/AdminChatbotsView.vue'), meta: { title: 'Admin · Chatbots', crumb: 'Chatbots' } },
      { path: 'query-logs', name: 'admin-query-logs', component: () => import('@/views/admin/AdminQueryLogsView.vue'), meta: { title: 'Admin · Query logs', crumb: 'Query logs' } },
      { path: 'settings', name: 'admin-settings', component: () => import('@/views/admin/AdminSettingsView.vue'), meta: { title: 'Admin · Settings', crumb: 'Settings' } },
      { path: 'audit-log', name: 'admin-audit-log', component: () => import('@/views/admin/AdminAuditLogsView.vue'), meta: { title: 'Admin · Audit log', crumb: 'Audit log' } },
    ],
  },
]

export default adminRoutes
