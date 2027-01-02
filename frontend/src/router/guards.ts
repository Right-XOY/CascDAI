import type { Router } from 'vue-router'

export function loginDestination(router: Router, next: unknown): string {
  if (typeof next !== 'string' || !next.startsWith('/') || next.startsWith('//')) return '/'
  const path = next.split(/[?#]/, 1)[0]
  if (/[\\\s]|%(?:2f|5c|25|2e|0[0-9a-f]|1[0-9a-f])/i.test(path)) return '/'
  try {
    const url = new URL(next, location.origin)
    if (url.origin !== location.origin || url.pathname !== path) return '/'
    const route = router.resolve(next)
    if (!route.name || route.name === 'missing' || route.name === 'login') return '/'
    return route.fullPath
  } catch {
    return '/'
  }
}
