<script setup lang="ts">
import { time } from '@/utils/format'
import type { Meta } from '@/types/models'
import QueryState from './QueryState.vue'
defineProps<{ data?: Meta; error: Error | null; loading: boolean }>()
defineEmits<{ retry: [] }>()

// The last row often opens below the fold. Follow its bottom edge as it grows.
function revealSources(event: Event) {
  const panel = event.currentTarget as HTMLDetailsElement
  function follow() {
    if (!panel.open || !panel.isConnected) return
    panel.scrollIntoView({ block: 'nearest', inline: 'nearest' })
    if (panel.getAnimations({ subtree: true }).length) requestAnimationFrame(follow)
  }
  if (panel.open) requestAnimationFrame(follow)
}
</script>
<template>
  <QueryState
    :layout="String($route.name)"
    :error="error"
    :stale="!!data"
    :loading="loading"
    @retry="$emit('retry')"
  >
    <template v-if="data">
      <slot />
      <details class="sources" @toggle="revealSources">
        <summary>
          数据与局限　·　快照 v{{ data.snapshot_version }}　·　策略 v{{ data.policy_version }}
        </summary>
        <p>
          评估时刻 {{ time(data.evaluation_time) }}　数据截至 {{ time(data.data_until) }}（北京时间）
        </p>
        <ul>
          <li v-for="s in data.limitations" :key="s">{{ s }}</li>
        </ul>
        <p>阈值摘要 {{ data.threshold_digest }}</p>
      </details>
    </template>
  </QueryState>
</template>
<style scoped>
.sources {
  font-size: 13px;
  color: var(--muted);
  padding-bottom: 0;
  scroll-margin-block: 16px;
}
</style>
