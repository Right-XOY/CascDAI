import { createRouter, createWebHistory } from 'vue-router'
import { useAuth } from '@/stores/auth'
import DefaultLayout from '@/layouts/DefaultLayout.vue'
const router = createRouter({
  history: createWebHistory(),
  scrollBehavior: () => ({ top: 0 }),
  routes: [
    { path: '/login', name: 'login', component: () => import('@/views/login/LoginView.vue') },
    {
      path: '/',
      component: DefaultLayout,
      children: [
        { path: '', name: 'home', component: { render: () => null } },
        {
          path: 'events',
          name: 'events',
          meta: { title: '事件列表' },
          component: () => import('@/views/disaster/DisasterListView.vue'),
        },
        {
          path: 'events/:eventId/overview',
          name: 'event-overview',
          meta: { title: '态势总览' },
          component: () => import('@/views/dashboard/DashboardView.vue'),
        },
        {
          path: 'events/:eventId/signals',
          name: 'event-signals',
          meta: { title: '信号与阈值' },
          component: () => import('@/views/disaster/SignalsView.vue'),
        },
        {
          path: 'events/:eventId/warning',
          name: 'event-warning',
          meta: { title: '预警与行动' },
          component: () => import('@/views/disaster/WarningView.vue'),
        },
        {
          path: 'events/:eventId/simulation',
          name: 'event-simulation',
          meta: { title: '链式推演' },
          component: () => import('@/views/simulation/SimulationView.vue'),
        },
        {
          path: 'events/:eventId/reports',
          name: 'event-reports',
          meta: { title: '解读报告' },
          component: () => import('@/views/report/ReportView.vue'),
        },
        {
          path: 'data',
          name: 'data',
          meta: { title: '数据与任务' },
          component: () => import('@/views/monitor/MonitorView.vue'),
        },
        {
          path: 'knowledge',
          name: 'knowledge',
          meta: { title: '知识卡片' },
          component: () => import('@/views/knowledge/KnowledgeGraphView.vue'),
        },
        {
          path: 'settings/thresholds',
          name: 'settings',
          meta: { title: '规则与策略', expert: true },
          component: () => import('@/views/settings/SettingsView.vue'),
        },
        {
          path: 'settings/users',
          name: 'users',
          meta: { title: '账号管理', admin: true },
          component: () => import('@/views/settings/UsersView.vue'),
        },
        {
          path: '/:pathMatch(.*)*',
          name: 'missing',
          component: () => import('@/views/error/NotFoundView.vue'),
        },
      ],
    },
  ],
})
router.beforeEach(async (to) => {
  const auth = useAuth()
  if (to.name === 'login') return auth.me ? { name: 'home' } : true
  try {
    if (await auth.identify()) {
      if ((to.meta.expert && !auth.expert) || (to.meta.admin && !auth.admin))
        return { name: 'missing', params: { pathMatch: ['forbidden'] } }
      return true
    }
  } catch {
    void auth.logout()
  }
  return { name: 'login', query: to.name === 'home' ? {} : { next: to.fullPath } }
})
router.afterEach((to) => {
  document.title = String(to.meta.title || '灾害链分析平台') + ' · ' + import.meta.env.VITE_APP_TITLE
})
window.addEventListener('session-expired', () => {
  void useAuth().logout()
  void router.replace({ name: 'login' })
})
export default router
