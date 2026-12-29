import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { useQuery } from '@tanstack/vue-query'
import { useRoute } from 'vue-router'
import { events, snapshots } from '@/api/modules/disaster'
import { useAuth } from './auth'
export const useApp = defineStore('app', () => {
  const auth = useAuth(),
    route = useRoute()
  const menu = ref(false),
    lastId = ref(sessionStorage.getItem('event') || '')
  watch(
    () => auth.me,
    (m) => {
      if (!m) {
        lastId.value = ''
        menu.value = false
      }
    },
  )
  const eq = useQuery({
    queryKey: ['events'],
    queryFn: ({ signal }) => events(signal),
    enabled: () => !!auth.me,
  })
  const list = computed(() => eq.data.value || [])
  const current = computed(() => {
    const id = route.params.eventId || route.query.event
    if (id) return list.value.find((i) => i.id === id)
    return (
      list.value.find((i) => i.id === lastId.value) ||
      list.value.find((i) => i.status === 'active') ||
      list.value[0]
    )
  })
  watch(current, (e) => {
    if (e && auth.me) {
      lastId.value = e.id
      sessionStorage.setItem('event', e.id)
    }
  })
  const id = computed(() => current.value?.id || '')
  const sq = useQuery({
    queryKey: computed(() => ['snapshots', id.value]),
    queryFn: ({ signal }) => snapshots(id.value, signal),
    enabled: () => !!id.value && !!auth.me,
  })
  const versions = computed(() => sq.data.value?.filter((s) => s.status === 'succeeded') || [])
  const active = computed(() => versions.value.find((s) => s.is_active))
  const selected = computed(() =>
    auth.expert && typeof route.query.snapshot === 'string' ? route.query.snapshot : undefined,
  )
  const snapshot = computed(() =>
    selected.value
      ? versions.value.find((s) => s.id === selected.value)
      : active.value || versions.value.find((s) => !s.summary.is_scenario),
  )
  const query = computed(() => (selected.value ? { snapshot: selected.value } : {}))
  const link = (name: string) => ({
    name,
    params: name.startsWith('event-') ? { eventId: id.value } : {},
    query: { ...query.value, event: name.startsWith('event-') ? undefined : id.value || undefined },
  })
  return {
    menu,
    current,
    id,
    list,
    versions,
    active,
    snapshot,
    selected,
    query,
    link,
    loading: computed(() => eq.isLoading.value || sq.isLoading.value),
    error: computed(() => eq.error.value || sq.error.value),
    reload: () => {
      void eq.refetch()
      if (id.value) void sq.refetch()
    },
  }
})
