<script setup lang="ts">
import { computed, ref } from 'vue'
import { Clock3, ChartSpline, ListChecks, Map } from '@lucide/vue'
import { useReading } from '@/queries/disaster'
import { useApp } from '@/stores/app'
import { num, pct, time, branches, stages } from '@/utils/format'
import type { Condition, State } from '@/types/models'
import WarningBanner from '../dashboard/WarningBanner.vue'
import ActionTimeline from '@/components/common/ActionTimeline.vue'
import ReadingPanel from '@/components/common/ReadingPanel.vue'
import BaseChart from '@/components/charts/BaseChart.vue'
import DisasterMap from '@/components/map/DisasterMap.vue'
const app = useApp(),
  { data, error, isLoading, refetch } = useReading('warning')
const overview = useReading('overview')
const picked = ref('')
const win = computed(
  () =>
    data.value?.plain.windows.find((w) => w.code === (picked.value || data.value?.plain.level)) ||
    data.value?.plain.windows[0],
)
const facts = computed(() => data.value?.technical.rules.find((r) => r.code === win.value?.code))
const f = computed(() => data.value?.technical.forecast)
const bandLabel = (key: string | undefined, state: State) =>
  data.value?.technical.rulers[key!]?.bands.find((b) => b.state === state)?.label || stages[state]
const condition = (c: Condition) => {
  switch (c.type) {
    case 'ruler_state_at_least':
      return (
        (data.value?.technical.rulers[c.metric_key!]?.plain_name || c.metric_key) +
        '达到' +
        bandLabel(c.metric_key, c.state!)
      )
    case 'trigger_branch_met':
      return branches[c.branch_key!]
    case 'soft_risk_at_least':
      return (
        (
          { q_src: '源区软风险', p_gully: '沟谷风险', percentile: '软风险背景分位' } as Record<
            string,
            string
          >
        )[c.metric_key!] +
        ' ≥ ' +
        num(c.threshold)
      )
    case 'forecast_probability_within':
      return c.horizon_h + ' 小时条件首达概率 ≥ ' + pct(c.threshold)
    default:
      return '仿真确认口岸可达'
  }
}
const chart = computed(() => {
  const points = f.value?.series || []
  const rule = data.value?.technical.rules
    .flatMap((r) => r.inputs)
    .find((i) => i.condition.type === 'forecast_probability_within')?.condition
  const horizon = rule?.horizon_h || 24
  return {
    xAxis: {
      type: 'category',
      data: points.map((p) => time(p.time, true)),
      axisLabel: { formatter: (s: string) => s.slice(0, 5), interval: 23 },
    },
    yAxis: { type: 'value', axisLabel: { formatter: '{value}%' } },
    series: [
      {
        name: horizon + ' 小时内累计首达占比 (%)',
        type: 'line',
        symbol: 'none',
        areaStyle: { opacity: 0.09 },
        data: points.map((p, i) => +(100 * (p.cdf - (points[i - horizon]?.cdf || 0))).toFixed(2)),
        markLine: {
          symbol: 'none',
          label: { position: 'insideEndTop', formatter: '参考线 {c}%' },
          data: [
            {
              yAxis: 100 * (rule?.threshold ?? f.value?.threshold ?? 0),
              lineStyle: { color: '#d36a28' },
            },
          ],
        },
      },
    ],
  }
})
</script>
<template>
  <ReadingPanel :data="data" :loading="isLoading" :error="error" @retry="refetch()">
    <template v-if="data && win && f">
      <WarningBanner :value="data.plain" detail />
      <section class="panel">
        <div class="panel-title">
          <h2>
            <Clock3 />
            行动窗口
          </h2>
          <small>选择等级查看对应条件和预案</small>
        </div>
        <ActionTimeline
          :items="data.plain.windows"
          :selected="win.code"
          :evaluation="data.evaluation_time"
          :event-time="app.current!.event_time"
          @choose="picked = $event"
        />
      </section>
      <div class="grid">
        <section class="panel stack tight">
          <h2 class="row">
            <ListChecks />
            {{ win.code }} {{ win.label }} · {{ win.active ? '建议行动' : '备用预案' }}
          </h2>
          <p class="muted">{{ win.basis }}</p>
          <div class="notice" v-if="win.notice">{{ win.notice }}</div>
          <div class="box" v-for="(a, i) in win.actions" :key="i">
            <strong>{{ a.priority }}. {{ a.text }}</strong>
            <p class="muted">责任提示 · {{ a.owner_hint }}</p>
          </div>
          <h3>条件核对</h3>
          <div v-for="(item, i) in facts?.inputs" :key="i" class="between">
            <span>
              {{ condition(item.condition) }}
              <small v-if="typeof item.value !== 'boolean'">
                （{{
                  typeof item.value === 'number'
                    ? item.condition.type === 'forecast_probability_within'
                      ? pct(item.value)
                      : num(item.value)
                    : bandLabel(item.condition.metric_key, item.value as State)
                }}）
              </small>
            </span>
            <span class="tag" :class="{ normal: item.matched }">
              {{ item.matched ? '满足' : '未满足' }}
            </span>
          </div>
          <small v-if="win.code === 'L3'">开启紧急窗口还须满足警戒条件且确认仿真可达。</small>
        </section>
        <section class="panel">
          <div class="panel-title">
            <h2>
              <ChartSpline />
              风险走势
            </h2>
            <small>窗口内条件首达分布</small>
          </div>
          <BaseChart :option="chart" label="逐小时滚动累计条件首达占比" />
          <p class="muted">
            评估后 24 小时内的条件首达占比为
            {{ pct(f.pi24) }}。曲线按截至各时刻的滚动时段累计，不能当作事件发生概率。
          </p>
        </section>
      </div>
      <section class="panel stack tight">
        <div class="between wrap">
          <h2 class="row">
            <Map />
            可能影响范围
          </h2>
          <strong>{{ f.envelope_km.map((n) => num(n)).join(' – ') }} km</strong>
        </div>
        <DisasterMap v-if="overview.data.value" :artifacts="overview.data.value.plain.artifacts" />
        <p class="muted">
          范围由历史类比与跨机制外推得出。图中仅展示已有沟道及轨迹，无法据此推断实际淹没区域。
        </p>
        <details>
          <summary>专业依据</summary>
          <dl class="kv">
            <dt>条件区间</dt>
            <dd>{{ f.conditional_interval.map((s) => time(s)).join(' 至 ') }} · {{ f.width_h }} 小时</dd>
            <dt>有效集合成员</dt>
            <dd>{{ num(f.effective_members) }}</dd>
            <dt>历史覆盖率</dt>
            <dd>{{ pct(f.coverage) }}，高覆盖率不能证明准确预报</dd>
            <dt>首次越线</dt>
            <dd>{{ time(f.earliest_crossing) }}</dd>
            <dt>规则编号</dt>
            <dd>{{ facts?.rule_ids.join('、') || '未命中' }}</dd>
            <dt>评估记录</dt>
            <dd>{{ data.assessment_id }}</dd>
          </dl>
        </details>
      </section>
    </template>
  </ReadingPanel>
</template>
