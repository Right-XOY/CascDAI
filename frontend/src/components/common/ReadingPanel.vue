<script setup lang="ts">
import { time } from '@/utils/format'
import type { Meta } from '@/types/models'
import QueryState from './QueryState.vue'
defineProps<{ data?: Meta; error: Error | null; loading: boolean }>()
defineEmits<{ retry: [] }>()
</script>
<template>
  <QueryState :error="error" :stale="!!data" :loading="loading" @retry="$emit('retry')" />
  <div class="stack" v-if="data">
    <slot />
    <details class="sources">
      <summary>
        数据与局限　·　快照 v{{ data.snapshot_version }}　·　策略 v{{ data.policy_version }}
      </summary>
      <p>评估时刻 {{ time(data.evaluation_time) }}　数据截至 {{ time(data.data_until) }}（北京时间）</p>
      <ul>
        <li v-for="s in data.limitations" :key="s">{{ s }}</li>
      </ul>
      <p>阈值摘要 {{ data.threshold_digest }}</p>
    </details>
  </div>
</template>
<style scoped>
.sources {
  font-size: 13px;
  color: var(--muted);
  padding-bottom: 0;
}
</style>
