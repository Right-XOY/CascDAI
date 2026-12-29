<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { SlidersHorizontal, RotateCcw } from '@lucide/vue'
import type { Ranges, Params, Param } from '@/types/models'
import { params } from '@/utils/format'
const props = defineProps<{ ranges: Ranges; expert: boolean; busy: boolean }>()
const emit = defineEmits<{ run: [mode: 'heavy' | 'quick', input: Params]; reset: [] }>()
const limits: Ranges = { mu: [0.03, 0.3], xi: [80, 700], E_s: [0, 0.002], E_w: [0, 0.0015] }
const steps = { mu: 0.001, xi: 1, E_s: 0.000001, E_w: 0.000001 }
const keys = Object.keys(props.ranges).filter((k) => k in params) as Param[]
const heavy = ref(false),
  values = ref<Params>({} as Params)
const bounds = computed(() => (heavy.value ? limits : props.ranges))
function reset() {
  values.value = Object.fromEntries(
    keys.map((k) => {
      const [a, b] = props.ranges[k]
      return [k, +((a + b) / 2).toFixed(6)]
    }),
  ) as Params
}
reset()
watch(heavy, reset)
watch(values, () => emit('reset'), { deep: true })
</script>
<template>
  <form class="panel stack" @submit.prevent="emit('run', heavy ? 'heavy' : 'quick', { ...values })">
    <div class="between">
      <h2 class="row">
        <SlidersHorizontal />
        情景试算
      </h2>
      <button type="button" aria-label="重置参数" class="icon" :disabled="busy" @click="reset">
        <RotateCcw />
      </button>
    </div>
    <div class="tabs" v-if="expert">
      <button type="button" :disabled="busy" :aria-pressed="!heavy" @click="heavy = false">
        快速试算
      </button>
      <button type="button" :disabled="busy" :aria-pressed="heavy" @click="heavy = true">
        60 m 重仿真
      </button>
    </div>
    <label v-for="k in keys" :key="k" class="stack tight">
      <span class="between">
        <span>
          {{ params[k] }}
          <small>{{ k }}</small>
        </span>
        <input
          type="number"
          :aria-label="params[k]"
          required
          :min="bounds[k][0]"
          :max="bounds[k][1]"
          :step="steps[k]"
          v-model.number="values[k]"
          :disabled="busy"
        />
      </span>
      <input
        type="range"
        :aria-label="params[k] + '滑块'"
        :min="bounds[k][0]"
        :max="bounds[k][1]"
        :step="steps[k]"
        v-model.number="values[k]"
        :disabled="busy"
      />
      <small class="between">
        <span>{{ bounds[k][0] }}</span>
        {{ bounds[k][1] }}
      </small>
    </label>
    <button class="btn primary" :disabled="busy">
      {{ busy ? '正在计算…' : heavy ? '提交重仿真任务' : '开始试算' }}
    </button>
    <small v-if="heavy">重算物理场可能需要数分钟，将生成独立情景快照。</small>
  </form>
</template>
<style scoped>
form {
  justify-content: space-between;
}
input[type='number'] {
  width: 112px;
  padding: 4px 7px;
  min-height: 32px;
}
label {
  font-weight: 600;
  gap: 7px;
}
.tabs {
  margin-top: -10px;
}
</style>
