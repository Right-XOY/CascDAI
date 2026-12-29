import { QueryClient } from '@tanstack/vue-query'
export const client = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60000,
      retry: (n, e) => n < 1 && (!('status' in e) || Number(e.status) >= 500),
      refetchOnWindowFocus: true,
    },
    mutations: { retry: false },
  },
})
export function invalidate(...names: string[]) {
  return Promise.all(names.map((name) => client.invalidateQueries({ queryKey: [name] })))
}
