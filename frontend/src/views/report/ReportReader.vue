<script setup lang="ts">
import { computed, ref } from 'vue'
import { useQuery } from '@tanstack/vue-query'
import { get } from '@/api/client'
import type { Report, Assessment, Knowledge } from '@/types/models'
import { time } from '@/utils/format'
import QueryState from '@/components/common/QueryState.vue'
const props = defineProps<{ id: string }>()
const { data, error, isLoading, refetch } = useQuery({
  queryKey: ['report', props.id],
  queryFn: ({ signal }) => get<Report>('/reports/' + props.id, {}, signal),
})
const sections = computed(() => data.value?.sections)
const selected = ref('')
const source = useQuery({
  queryKey: computed(() => ['reference', props.id, selected.value]),
  enabled: () => !!data.value && !!selected.value,
  queryFn: async ({ signal }) => {
    const key = selected.value,
      r = data.value!
    if (key.startsWith('card:')) {
      const card = await get<Knowledge>('/knowledge-cards/' + key.slice(5), {}, signal)
      return [card.title + ' · v' + card.version, card.notice, card.content].filter(Boolean).join('\n')
    }
    if (key.startsWith('assessment:')) {
      const a = await get<{ response: Assessment }>(
        '/warning-assessments/' + r.warning_assessment,
        {},
        signal,
      )
      return JSON.stringify(
        {
          level: a.response.plain.level,
          policy_version: a.response.policy_version,
          rules: a.response.technical.rules,
        },
        null,
        2,
      )
    }
    const snapshot = await get<{ payload: unknown }>('/snapshots/' + r.snapshot, {}, signal)
    const value = key
      .split('.')
      .reduce<unknown>(
        (v, k) =>
          v && typeof v === 'object' && Object.hasOwn(v, k)
            ? (v as Record<string, unknown>)[k]
            : undefined,
        snapshot.payload,
      )
    return JSON.stringify(value, null, 2) || '未找到该字段'
  },
})
</script>
<template>
  <QueryState :loading="isLoading" :error="error" @retry="refetch()" />
  <article v-if="data && sections" class="stack data-enter">
    <h2>{{ data.title }}</h2>
    <div class="notice">{{ sections.notice }}</div>
    <small>
      评估 {{ time(sections.evaluation_time) }} · 数据截至 {{ time(sections.data_until) }}
      <br />
      {{ data.model_name || '确定性模板' }} · {{ data.prompt_template_version }}
    </small>
    <section>
      <h3>01　态势摘要</h3>
      <p>{{ sections.summary }}</p>
    </section>
    <details>
      <summary>02　信号解读</summary>
      <p v-for="(text, k) in sections.signals" :key="k">{{ text }}</p>
    </details>
    <section>
      <h3>03　预警与行动窗口</h3>
      <p>{{ sections.warning }}</p>
    </section>
    <section>
      <h3>04　建议行动</h3>
      <p v-for="(line, i) in sections.actions" :key="i">{{ line }}</p>
      <span v-if="!sections.actions.length">暂无激活的行动项</span>
    </section>
    <section>
      <h3>05　局限与不确定性</h3>
      <ul>
        <li v-for="(line, i) in sections.limitations" :key="i">{{ line }}</li>
      </ul>
    </section>
    <section>
      <h3>06　引用依据</h3>
      <select aria-label="查看引用" v-model="selected">
        <option disabled value="">选择引用字段或知识卡片</option>
        <option v-for="key in sections.references" :key="key">{{ key }}</option>
      </select>
      <QueryState
        :loading="source.isLoading.value"
        :error="source.error.value"
        @retry="source.refetch()"
      />
      <pre v-if="source.data.value" class="data-enter">{{ source.data.value }}</pre>
    </section>
  </article>
</template>
<style scoped>
article {
  line-height: 1.9;
  overflow-wrap: anywhere;
}
h3 {
  color: var(--primary);
  margin-bottom: 10px;
}
details {
  padding-bottom: 0;
}
select {
  width: 100%;
}
p + p {
  margin-top: 9px;
}
</style>
