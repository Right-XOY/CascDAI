<script setup lang="ts">
import type { Condition, Rule, State } from '@/types/models'
import { stages, branches } from '@/utils/format'
const props = defineProps<{ node: Condition; rules: Rule[]; depth: number }>()
const types: Record<string, string> = {
  any_of: '任一条件满足',
  all_of: '所有条件满足',
  not: '取反',
  ruler_state_at_least: '标尺至少达到',
  trigger_branch_met: '触发条件',
  soft_risk_at_least: '软风险至少达到',
  forecast_probability_within: '时段条件首达概率至少达到',
  simulation_reach_confirmed: '仿真确认口岸可达',
}
const defaultRiskPercentile = 0.9
const defaultForecast = { horizon_h: 24, threshold: 0.2 }
const leaf = (): Condition => ({ type: 'trigger_branch_met', branch_key: 'hard' })
function change(event: Event) {
  const type = (event.target as HTMLSelectElement).value
  let next: Condition
  switch (type) {
    case 'any_of':
    case 'all_of':
      next = { op: type, conditions: props.node.conditions || [leaf()] }
      break
    case 'not':
      next = { op: 'not', condition: leaf() }
      break
    case 'ruler_state_at_least':
      next = { type, metric_key: props.rules[0]?.metric_key, state: 'watch' }
      break
    case 'soft_risk_at_least':
      next = { type, metric_key: 'percentile', threshold: defaultRiskPercentile }
      break
    case 'forecast_probability_within':
      next = { type, ...defaultForecast }
      break
    case 'simulation_reach_confirmed':
      next = { type, target: 'port' }
      break
    default:
      next = leaf()
  }
  for (const key of Object.keys(props.node)) delete props.node[key as keyof Condition]
  Object.assign(props.node, next)
}
</script>
<template>
  <div class="condition stack tight">
    <div class="wrap">
      <select aria-label="条件类型" :value="node.op || node.type" @change="change">
        <option
          v-for="(name, k) in types"
          :key="k"
          :value="k"
          :disabled="depth >= 8 && ['any_of', 'all_of', 'not'].includes(String(k))"
        >
          {{ name }}
        </option>
      </select>
      <template v-if="node.state">
        <select v-model="node.metric_key" aria-label="标尺">
          <option v-for="r in rules" :key="r.id" :value="r.metric_key">{{ r.plain_name }}</option>
        </select>
        <select v-model="node.state" aria-label="状态">
          <option v-for="(name, k) in stages" :key="k" :value="k">
            {{
              rules
                .find((r) => r.metric_key === node.metric_key)
                ?.bands.find((b) => b.state === (k as State))?.label || name
            }}
          </option>
        </select>
      </template>
      <select v-if="node.branch_key" v-model="node.branch_key" aria-label="触发分支">
        <option v-for="(name, k) in branches" :key="k" :value="k">{{ name }}</option>
      </select>
      <select
        v-if="node.type === 'soft_risk_at_least'"
        v-model="node.metric_key"
        aria-label="软风险指标"
      >
        <option value="q_src">源区软风险</option>
        <option value="p_gully">沟谷风险</option>
        <option value="percentile">背景分位</option>
      </select>
      <template v-if="node.horizon_h != null">
        <input
          aria-label="时段小时"
          type="number"
          min="1"
          max="120"
          required
          v-model.number="node.horizon_h"
        />
        小时
      </template>
      <input
        v-if="node.threshold != null"
        aria-label="条件边界"
        type="number"
        min="0"
        max="1"
        step="any"
        required
        v-model.number="node.threshold"
      />
    </div>
    <ConditionEditor v-if="node.condition" :node="node.condition" :rules="rules" :depth="depth + 1" />
    <div v-for="(child, i) in node.conditions" :key="i">
      <ConditionEditor :node="child" :rules="rules" :depth="depth + 1" />
      <button
        class="text"
        type="button"
        v-if="node.conditions!.length > 1"
        @click="node.conditions!.splice(i, 1)"
      >
        移除此条件
      </button>
    </div>
    <button
      type="button"
      class="btn"
      v-if="node.conditions && node.conditions.length < 32"
      @click="node.conditions.push(leaf())"
    >
      添加条件
    </button>
  </div>
</template>
<style scoped>
.condition {
  border-left: 2px solid #b7d9ce;
  padding-left: 10px;
}
.condition input {
  width: 88px;
}
.condition select {
  width: auto;
}
</style>
