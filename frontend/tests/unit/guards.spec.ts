import { expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { loginDestination } from '@/router/guards'

const router = createRouter({
  history: createMemoryHistory(),
  routes: [
    { name: 'events', path: '/events', component: {} },
    { name: 'login', path: '/login', component: {} },
    { name: 'missing', path: '/:pathMatch(.*)*', component: {} },
  ],
})

it.each([
  null,
  ['//host'],
  '//host',
  '/\\host',
  '/%5chost',
  '/%252fhost',
  '/a/..//host',
  '/login',
  '/bad',
  'https://host',
])('拒绝无效登录跳转 %s', (next) => expect(loginDestination(router, next)).toBe('/'))
it('保留同源页面的查询参数与锚点', () => {
  const next = '/events?event=a#details'
  expect(loginDestination(router, next)).toBe(next)
})
