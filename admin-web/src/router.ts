import { createRouter, createWebHistory } from 'vue-router'
import { useSessionStore } from './stores/session'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', component: () => import('./views/LoginView.vue') },
    { path: '/', redirect: '/workspace/overview' },
    { path: '/workspace', component: () => import('./views/WorkspaceView.vue'), children: [
      { path: 'overview', component: () => import('./views/OverviewView.vue') },
      { path: 'telegram-users', component: () => import('./views/UsersView.vue') },
      { path: 'conversations', component: () => import('./views/ConversationsView.vue') },
      { path: 'content', component: () => import('./views/ContentView.vue') },
      { path: 'audit-logs', component: () => import('./views/DataView.vue'), props: { endpoint: 'audit-logs', title: '审计日志' } },
      { path: 'admins', component: () => import('./views/AdminsView.vue'), meta: { roles: ['admin'] } },
      { path: 'settings', component: () => import('./views/SettingsView.vue'), meta: { roles: ['admin'] } },
    ] },
  ],
})

router.beforeEach(async (to) => {
  const session = useSessionStore()
  if (!session.user) await session.restore()
  if (to.path !== '/login' && !session.user) return '/login'
  if (to.path === '/login' && session.user) return '/workspace/overview'
  const roles = to.meta.roles as string[] | undefined
  if (roles && session.user && !roles.includes(session.user.role)) return '/workspace/overview'
})
