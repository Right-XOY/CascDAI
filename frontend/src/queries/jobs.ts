import { useQuery } from '@tanstack/vue-query'
import { ref, computed, watch } from 'vue'
import { get, post } from '@/api/client'
import { invalidate } from './queryClient'
import type { Job } from '@/types/models'
export const pending = (job?: Job) => job?.status === 'queued' || job?.status === 'running'
export function useJob() {
  const id = ref(''),
    sending = ref(false),
    error = ref(''),
    busy = computed(() => !!id.value || sending.value)
  let complete: ((job: Job) => void | Promise<void>) | undefined
  const q = useQuery({
    queryKey: computed(() => ['job', id.value]),
    enabled: () => !!id.value,
    queryFn: ({ signal }) => get<Job>('/jobs/' + id.value, {}, signal),
    refetchInterval: (query) => (pending(query.state.data) ? 1500 : false),
  })
  watch(q.error, (err) => {
    if (err) {
      id.value = ''
      error.value = err.message + '，可到数据与任务查看进度'
    }
  })
  watch(q.data, async (job) => {
    if (!job || pending(job)) return
    try {
      if (job.status === 'succeeded') await complete?.(job)
      else error.value = job.error_message || '任务已取消'
    } catch (e) {
      error.value = (e as Error).message
    } finally {
      id.value = ''
      void invalidate('jobs', 'datasets', 'snapshots', 'reports')
    }
  })
  async function start(path: string, payload: object = {}, done?: typeof complete) {
    if (busy.value) return
    sending.value = true
    error.value = ''
    complete = done
    try {
      id.value = (await post<{ job_id: string }>(path, payload, true)).job_id
      void invalidate('jobs')
    } catch (e) {
      error.value = (e as Error).message
    } finally {
      sending.value = false
    }
  }
  return { start, busy, error, job: q.data }
}
