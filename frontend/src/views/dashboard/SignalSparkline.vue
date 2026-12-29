<script setup lang="ts">
import { computed, useId } from 'vue'
import type { Ruler } from '@/types/models'
import { time } from '@/utils/format'

const props = defineProps<{ history: Ruler['history']; start: number; end: number }>()
const fill = useId()
const chart = computed(() => {
  const { history, start, end } = props
  if (history.length < 2 || !(end > start)) return
  const values = history.map((p) => p.value)
  const low = Math.min(...values)
  const span = Math.max(...values) - low
  const points = history.map((p) => ({
    x: 3 + ((Date.parse(p.time) - start) / (end - start)) * 114,
    y: span ? 36 - ((p.value - low) / span) * 30 : 21,
  }))
  const line = points.map((p) => p.x + ',' + p.y).join(' ')
  const last = points[points.length - 1]
  const day = (idx: number) => time(history[idx].time, true).slice(0, 5)
  return {
    line,
    last,
    area: line + ' ' + last.x + ',44 ' + points[0].x + ',44',
    label: day(0) + ' 至 ' + day(history.length - 1) + ' 走势',
  }
})
</script>
<template>
  <svg
    v-if="chart"
    class="sparkline data-enter"
    viewBox="0 0 120 44"
    role="img"
    :aria-label="chart.label"
    preserveAspectRatio="none"
  >
    <title>{{ chart.label }}</title>
    <defs>
      <linearGradient :id="fill" x1="0" y1="0" x2="0" y2="1">
        <stop stop-color="currentColor" stop-opacity=".23" />
        <stop offset="1" stop-color="currentColor" stop-opacity="0" />
      </linearGradient>
    </defs>
    <polygon :points="chart.area" :fill="'url(#' + fill + ')'" />
    <polyline
      :points="chart.line"
      fill="none"
      stroke="currentColor"
      vector-effect="non-scaling-stroke"
      stroke-width="2"
      stroke-linejoin="round"
      stroke-linecap="round"
    />
    <circle
      :cx="chart.last.x"
      :cy="chart.last.y"
      r=".1"
      stroke="currentColor"
      stroke-width="6"
      vector-effect="non-scaling-stroke"
    />
  </svg>
  <small v-else>暂无走势</small>
</template>
<style scoped>
.sparkline {
  display: block;
  width: 100%;
  height: 44px;
  overflow: visible;
  color: #108674;
}
</style>
