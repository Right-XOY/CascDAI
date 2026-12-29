<script setup lang="ts">
import { computed } from 'vue'
import type { ActionWindow } from '@/types/models'
import { range, time } from '@/utils/format'
const props = defineProps<{
  items: ActionWindow[]
  evaluation: string
  eventTime: string
  selected: string
}>()
defineEmits<{ choose: [code: string] }>()
const bounds = computed(() => {
  const dates = [
    props.evaluation,
    props.eventTime,
    ...props.items.flatMap((w) => (w.active ? [w.start!, w.end!] : [])),
  ].map(Date.parse)
  const start = Math.min(...dates),
    end = Math.max(...dates)
  return { start, length: Math.max(end - start, 3600000) }
})
const pos = (s: string) => (100 * (Date.parse(s) - bounds.value.start)) / bounds.value.length
</script>
<template>
  <div class="timeline">
    <div class="wrap">
      <small>
        <i></i>
        评估 {{ time(evaluation, true) }}
      </small>
      <small>
        <i class="event"></i>
        事件 {{ time(eventTime, true) }}
      </small>
    </div>
    <button
      v-for="w in items"
      :key="w.code"
      :aria-pressed="selected === w.code"
      :class="w.code"
      @click="$emit('choose', w.code)"
    >
      <b>{{ w.code }} {{ w.label }}</b>
      <span class="line">
        <span
          v-if="w.active"
          :style="{ left: pos(w.start!) + '%', width: pos(w.end!) - pos(w.start!) + '%' }"
          :title="range(w.start, w.end)"
        ></span>
        <i :style="{ left: pos(evaluation) + '%' }"></i>
        <i class="event" :style="{ left: pos(eventTime) + '%' }"></i>
      </span>
      <span class="dates">{{ range(w.start, w.end) }}</span>
    </button>
  </div>
</template>
<style scoped lang="scss">
.timeline {
  display: grid;
  gap: 8px;
}
.wrap {
  justify-content: flex-end;
  margin-bottom: 8px;
  small {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  i {
    height: 15px;
  }
}
button {
  display: grid;
  align-items: center;
  gap: 16px;
  grid-template-columns: 76px 1fr 216px;
  background: #f8faf9;
  border: 1px solid transparent;
  border-radius: 9px;
  padding: 14px;
  text-align: left;
  b {
    color: var(--tone);
  }
  &[aria-pressed='true'],
  &:hover {
    border-color: var(--hue);
    background: var(--pale);
  }
}
.line {
  position: relative;
  background: #dde5e3;
  height: 15px;
  border-radius: 6px;
  span,
  i {
    position: absolute;
  }
  span {
    height: 100%;
    background: var(--hue);
    border-radius: 6px;
  }
  i {
    top: -6px;
  }
}
i {
  height: 27px;
  border-left: 2px solid var(--deep);
  &.event {
    border-left: 2px dashed #3a4250;
  }
}
.dates {
  font-size: 13px;
  text-align: right;
}
@media (max-width: 710px) {
  button {
    grid-template-columns: 65px 1fr;
    gap: 10px;
    padding: 12px;
  }
  .dates {
    grid-column: 1/-1;
    text-align: left;
  }
  .wrap {
    justify-content: flex-start;
  }
}
</style>
