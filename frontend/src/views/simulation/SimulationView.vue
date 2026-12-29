<script setup lang="ts">
import { computed, ref } from 'vue'
import { Route, ChartScatter } from '@lucide/vue'
import { useApp } from '@/stores/app'
import { useAuth } from '@/stores/auth'
import { post } from '@/api/client'
import { useReading } from '@/queries/disaster'
import { useJob } from '@/queries/jobs'
import { confirmAction } from '@/utils/feedback'
import { num, pct, params, tracks, range } from '@/utils/format'
import type { Params, Param, Scenario } from '@/types/models'
import ReadingPanel from '@/components/common/ReadingPanel.vue'
import BaseChart from '@/components/charts/BaseChart.vue'
import DisasterMap from '@/components/map/DisasterMap.vue'
import ScenarioPanel from './ScenarioPanel.vue'
const app = useApp(),
  auth = useAuth()
const { data, isLoading, error, refetch } = useReading('simulation')
const { busy, start, error: jobError } = useJob()
const result = ref<Scenario>(),
  running = ref(false),
  trialId = ref(''),
  param = ref<Param>('mu')
const estimate = computed(() => result.value?.plain.estimate)
const chart = computed(() => {
  const rows = data.value?.technical.simulation.sensitivity || []
  return {
    tooltip: { trigger: 'item', confine: true, renderMode: 'richText' },
    xAxis: { type: 'value', scale: true },
    yAxis: { type: 'value', name: '运动距离 (km)' },
    legend: { top: 0, right: 10 },
    series: [false, true].map((reached) => ({
      name: reached ? '可达' : '未达',
      type: 'scatter',
      symbol: reached ? 'triangle' : 'circle',
      symbolSize: 9,
      data: rows
        .filter((s) => (s.arrival_s != null) === reached)
        .map((s) => [Number(num(s[param.value], 6)), +num(s.runout_km)]),
    })),
  }
})
function reset() {
  result.value = undefined
  jobError.value = ''
  trialId.value = ''
}
async function run(mode: 'quick' | 'heavy', input: Params) {
  const path = '/events/' + app.id + '/scenarios',
    body = { mode, params: input, snapshot_id: app.snapshot!.id }
  reset()
  if (mode === 'heavy') {
    if (await confirmAction('重仿真将启动高开销计算并保存独立情景快照，确定提交？'))
      await start(path, body, (job) => {
        trialId.value = job.result.snapshot_id || ''
      })
    return
  }
  running.value = true
  try {
    result.value = await post<Scenario>(path, body)
  } catch (e) {
    jobError.value = (e as Error).message
  } finally {
    running.value = false
  }
}
</script>
<template>
  <ReadingPanel :loading="isLoading" :error="error" :data="data" @retry="refetch()">
    <template v-if="data">
      <div class="notice">情景推演仅供历史对照，不能用于预报。{{ data.technical.simulation.scope }}</div>
      <div class="grid simulation">
        <div class="stack">
          <section class="panel stack tight" style="flex: 1">
            <div class="between wrap">
              <h2 class="row">
                <Route />
                双轨推演
              </h2>
              <small>口岸沿程 {{ num(data.plain.target_km) }} km</small>
            </div>
            <DisasterMap :artifacts="data.plain.artifacts" playback :estimate="estimate?.runout_km" />
          </section>
          <div class="grid">
            <div class="panel stack tight" v-for="t in data.plain.tracks" :key="t.key">
              <div class="between">
                <h3>{{ tracks[t.key] || t.key }}</h3>
                <span class="tag" :class="{ alert: t.reached }">
                  {{ t.reached ? '可达 · ' + num(t.arrival_s) + ' s' : '未确认可达' }}
                </span>
              </div>
              <div>
                <b class="big">{{ num(t.runout_km) }}</b>
                km
              </div>
              <small>{{ t.phase }} · 固体物质占比 {{ pct(t.final_cv) }}</small>
            </div>
          </div>
        </div>
        <ScenarioPanel
          :ranges="data.plain.scenario_params"
          :expert="auth.expert && app.current?.status !== 'archived'"
          :busy="busy || running"
          @run="run"
          @reset="reset"
        />
      </div>
      <div class="error" role="alert" v-if="jobError">{{ jobError }}</div>
      <router-link class="btn" v-if="trialId" :to="{ query: { snapshot: trialId } }">
        查看新情景快照
      </router-link>
      <section class="panel stack tight" v-if="result && estimate" role="status">
        <h2>
          试算结果 · {{ result.plain.previous_level }} → {{ result.plain.level }}
          {{ result.plain.label }}
        </h2>
        <strong>
          运动距离约 {{ num(estimate.runout_km) }} km ·
          {{ estimate.reached ? '可达，约 ' + num(estimate.arrival_s) + ' 秒' : '未确认可达' }} ·
          {{ estimate.phase }} · 固体物质占比 {{ pct(estimate.final_cv) }}
        </strong>
        <div class="wrap">
          <span class="tag" v-for="(label, k) in params" :key="k">
            {{ label }} {{ num(estimate[k], 7) }}
          </span>
        </div>
        <p v-for="w in result.plain.windows.filter((w) => w.active)" :key="w.code">
          {{ w.label }} · {{ range(w.start, w.end) }}
        </p>
        <small>
          采用样本 #{{ estimate.sample }}，{{
            estimate.method
          }}。图中仅标注沿程估算终点，流深仍为原快照数据。
        </small>
      </section>
      <section class="panel">
        <div class="panel-title">
          <h2>
            <ChartScatter />
            参数敏感性
          </h2>
          <select aria-label="敏感性参数" v-model="param">
            <option v-for="(label, k) in params" :key="k" :value="k">{{ label }}</option>
          </select>
        </div>
        <BaseChart :option="chart" label="敏感性样本中参数与运动距离的散点分布" />
        <small>
          横轴为{{ params[param] }}，纵轴为运动距离。多个参数共同变化，不能由此推断单一参数的因果作用。
        </small>
      </section>
    </template>
  </ReadingPanel>
</template>
<style scoped>
.simulation {
  grid-template-columns: minmax(0, 1fr) minmax(320px, 32%);
}
@media (max-width: 1040px) {
  .simulation {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
