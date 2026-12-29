<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { init, use, type EChartsCoreOption, type ECharts } from 'echarts/core'
import { LineChart, ScatterChart, BarChart } from 'echarts/charts'
import {
  TooltipComponent,
  GridComponent,
  MarkLineComponent,
  LegendComponent,
  AriaComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
use([
  LineChart,
  BarChart,
  ScatterChart,
  TooltipComponent,
  GridComponent,
  MarkLineComponent,
  LegendComponent,
  AriaComponent,
  CanvasRenderer,
])
const props = defineProps<{ option: EChartsCoreOption; label: string }>()
const root = ref<HTMLElement>()
let chart: ECharts | undefined, observer: ResizeObserver
function render() {
  chart?.setOption(
    {
      animation: false,
      color: ['#14796c', '#d6732a', '#bf4138'],
      textStyle: { fontFamily: 'Microsoft YaHei, sans-serif', color: '#607371' },
      grid: { left: 14, right: 20, top: 36, bottom: 14, containLabel: true },
      tooltip: { trigger: 'axis', confine: true, renderMode: 'richText' },
      ...props.option,
    },
    true,
  )
}
onMounted(() => {
  chart = init(root.value!)
  render()
  observer = new ResizeObserver(() => chart?.resize())
  observer.observe(root.value!)
})
watch(() => props.option, render)
onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
})
</script>
<template>
  <div ref="root" role="img" :aria-label="label" style="height: 260px; width: 100%"></div>
</template>
