<script setup lang="ts">
import { ref, computed, defineAsyncComponent } from 'vue'
import { useCards } from '@/queries/knowledge'
import { num, time, period } from '@/utils/format'
import type { Ruler } from '@/types/models'
import ThresholdRuler from '@/components/common/ThresholdRuler.vue'
const BaseChart = defineAsyncComponent(() => import('@/components/charts/BaseChart.vue'))
const props = defineProps<{ signal: Ruler; rank?: number }>()
const { data: cards, error } = useCards(props.signal.metric_key)
const evidence = computed(() => props.signal.evidence.technical),
  multi = ref(false)
const chart = computed(() => {
  const s = props.signal,
    w = evidence.value.windows || []
  return multi.value
    ? {
        legend: { top: 0, right: 10 },
        xAxis: { type: 'category', data: w.map((v) => v.k_days + ' 天') },
        yAxis: { type: 'value', name: s.unit },
        series: [
          { name: '事件值', type: 'bar', data: w.map((v) => v.event) },
          { name: '背景中位数', type: 'bar', data: w.map((v) => v.bg_median) },
        ],
      }
    : {
        xAxis: {
          type: 'category',
          boundaryGap: false,
          data: s.history.map((v) => time(v.time, true).slice(0, 5)),
        },
        yAxis: { type: 'value', name: s.unit, scale: true },
        series: [
          {
            type: 'line',
            name: s.plain_name,
            data: s.history.map((v) => Number(num(v.value))),
            symbolSize: 6,
            areaStyle: { opacity: 0.1 },
            markLine: {
              symbol: 'none',
              label: { position: 'insideEndTop', formatter: '{b}' },
              data: s.bands.slice(1).map((b, i) => ({
                name: b.label,
                yAxis: b.value,
                lineStyle: { color: ['#ce9514', '#d46521', '#c42d3f'][i] },
              })),
            },
          },
        ],
      }
})
</script>
<template>
  <div class="stack">
    <div class="box stack tight">
      <div class="between">
        <div>
          <b class="big">{{ num(signal.current_value) }}</b>
          {{ signal.unit }} · {{ period(signal.window) }}
        </div>
        <span class="tag" :class="signal.state">{{ signal.state_label }}</span>
      </div>
      <ThresholdRuler :signal="signal" />
    </div>
    <section>
      <h3>信号含义</h3>
      <p>{{ signal.plain_meaning }}</p>
      <p v-if="rank">本次气象关联排序第 {{ rank }} 位。关联强度不代表因果关系。</p>
      <p v-if="error" class="error">{{ error.message }}</p>
      <template v-for="card in cards" :key="card.id">
        <div v-if="card.content !== signal.plain_meaning || card.notice" class="box">
          <b>{{ card.title }}</b>
          <span class="tag watch" v-if="card.notice">{{ card.notice }}</span>
          <p>{{ card.content }}</p>
        </div>
      </template>
    </section>
    <section v-if="signal.history.length">
      <div class="tabs">
        <button :aria-pressed="!multi" @click="multi = false">近期走势</button>
        <button v-if="evidence.windows?.length" :aria-pressed="multi" @click="multi = true">
          多窗口对照
        </button>
      </div>
      <BaseChart :option="chart" :label="signal.plain_name + '走势与标尺'" />
    </section>
    <details>
      <summary>专业依据</summary>
      <dl class="kv">
        <dt>原始指标</dt>
        <dd>{{ signal.metric_key }} · {{ signal.current_value }} {{ signal.unit }}</dd>
        <dt>规则</dt>
        <dd>v{{ evidence.rule_version }} · {{ evidence.rule_id }}</dd>
        <dt>快照字段</dt>
        <dd>{{ signal.evidence.snapshot_path }}</dd>
        <dt>阈值来源</dt>
        <dd>{{ signal.thresholds[0]?.meaning || '—' }}</dd>
        <dt v-if="evidence.calibration != null">物理标定</dt>
        <dd v-if="evidence.calibration != null">{{ num(evidence.calibration) }}</dd>
        <dt v-if="evidence.background != null">背景中位数</dt>
        <dd v-if="evidence.background != null">{{ num(evidence.background) }}</dd>
      </dl>
      <pre>{{ JSON.stringify(evidence, null, 2) }}</pre>
    </details>
  </div>
</template>
<style scoped>
p {
  line-height: 1.9;
  margin: 6px 0;
}
</style>
