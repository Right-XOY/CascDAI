import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'
import { read } from '@/api/modules/disaster'
import { useApp } from '@/stores/app'
import type { Readings } from '@/types/models'
export function useReading<K extends keyof Readings>(kind: K) {
  const app = useApp()
  return useQuery<Readings[K]>({
    queryKey: computed(() => ['reading', app.id, app.snapshot?.id, kind]),
    queryFn: ({ signal }) => read(app.id, app.snapshot!.id, kind, signal),
    enabled: () => !!app.snapshot,
  })
}
