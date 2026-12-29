<script setup lang="ts">
import { computed } from 'vue'
import { ElTooltip } from 'element-plus'
import type { Signal } from '@/types/models'
import { num, pct } from '@/utils/format'
const props = defineProps<{ signal: Signal; compact?: boolean }>()
// Each band occupies one quarter. Extend the two open bands by their nearest interval.
const position = computed(() => {
  const s = props.signal,
    sign = s.direction === 'higher_worse' ? 1 : -1
  const [a, b, c] = s.bands.slice(1).map((x) => x.value! * sign),
    x = s.current_value * sign
  const stops = [2 * a - b, a, b, c, 2 * c - b]
  const i = s.bands.findIndex((b) => b.state === s.state)
  return Math.min(99, Math.max(1, (i + (x - stops[i]) / (stops[i + 1] - stops[i])) * 25))
})
const description = computed(() =>
  props.signal.bands
    .slice(1)
    .map(
      (b) =>
        b.label +
        ' ' +
        (props.signal.direction === 'higher_worse' ? '≥' : '≤') +
        ' ' +
        num(b.value) +
        ' ' +
        props.signal.unit,
    )
    .join(' · '),
)
</script>
<template>
  <div class="scale" :class="{ compact }">
    <ElTooltip :content="description" :show-after="300" placement="top" :disabled="compact">
      <div
        class="bar"
        role="img"
        :aria-label="
          signal.state_label + '，当前值 ' + num(signal.current_value) + signal.unit + '，' + description
        "
      >
        <span v-for="b in signal.bands" :key="b.state" :class="b.state"></span>
        <i :style="{ left: position + '%' }"></i>
      </div>
    </ElTooltip>
    <template v-if="!compact">
      <div class="marks">
        <small v-for="b in signal.bands.slice(1)" :key="b.state">{{ num(b.value) }}</small>
      </div>
      <small>
        {{ signal.direction === 'higher_worse' ? '越高风险越大' : '越低风险越大' }} ·
        {{
          signal.distance.next_threshold_label
            ? '距' +
              signal.distance.next_threshold_label +
              (signal.distance.to_next_threshold_ratio == null
                ? '边界 ' + num(0)
                : ' ' + pct(signal.distance.to_next_threshold_ratio))
            : '已达最高档'
        }}
      </small>
    </template>
  </div>
</template>
<style scoped lang="scss">
.scale {
  padding-top: 6px;
}
.bar {
  display: flex;
  gap: 3px;
  position: relative;
  align-items: center;
  span {
    height: 6px;
    flex: 1;
    background: var(--hue);
    opacity: 0.84;
    border-radius: 3px;
  }
  i {
    position: absolute;
    transform: translateX(-50%);
    width: 6px;
    height: 15px;
    border: 1.5px solid white;
    border-radius: 4px;
    background: #182d2a;
    box-shadow: 0 0 1px #182d2a;
  }
}
.compact {
  padding: 0;
  .bar span {
    height: 5px;
  }
}
.marks {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  padding-inline: 12.5%;
  text-align: center;
  margin: 9px 0 12px;
  small {
    white-space: nowrap;
  }
}
</style>
