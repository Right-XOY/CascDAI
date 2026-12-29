import { useQuery } from '@tanstack/vue-query'
import { all } from '@/api/client'
import type { Knowledge } from '@/types/models'
export function useCards(metric_key?: string) {
  return useQuery({
    queryKey: ['cards', metric_key],
    queryFn: ({ signal }) => all<Knowledge>('/knowledge-cards', { is_active: true, metric_key }, signal),
  })
}
