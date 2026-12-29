<script setup lang="ts">
import {
  TrendingUp,
  TrendingDown,
  Minus,
  Sun,
  Wind,
  Thermometer,
  CloudRain,
  Droplets,
  Snowflake,
  Waves,
  Mountain,
  ChevronRight,
} from '@lucide/vue'
import { computed } from 'vue'
import { num, pct, period } from '@/utils/format'
import type { Signal } from '@/types/models'
import ThresholdRuler from './ThresholdRuler.vue'
const props = defineProps<{ signal: Signal; compact?: boolean }>()
const change = computed(() => {
  const { direction, change_rate, period: window } = props.signal.trend
  if (change_rate === null) return '静态值'
  const label = direction === 'up' ? '上升' : direction === 'down' ? '下降' : '持平'
  return period(window) + label + pct(Math.abs(change_rate))
})
const icon = computed(
  () =>
    (
      ({
        ta: Thermometer,
        api: Waves,
        le: Waves,
        h: Sun,
        precip: CloudRain,
        pdd: Snowflake,
        rsd: Sun,
        ws: Wind,
        rh: Droplets,
      }) as Record<string, typeof Sun>
    )[props.signal.metric_key.split('_')[0]] || Mountain,
)
</script>
<template>
  <button
    class="signal stack tight"
    :class="{ compact, panel: !compact }"
    :aria-label="'查看' + signal.plain_name + '详情'"
    :aria-description="
      compact
        ? [num(signal.current_value) + signal.unit, signal.state_label, change].join('，')
        : undefined
    "
  >
    <div class="between">
      <div class="row">
        <span class="metric-icon"><component :is="icon" /></span>
        <strong>{{ signal.plain_name }}</strong>
        <small>{{ period(signal.window) }}</small>
      </div>
      <span v-if="!compact" class="tag" :class="signal.state">{{ signal.state_label }}</span>
    </div>
    <div class="between reading">
      <div class="row">
        <b class="big">{{ num(signal.current_value) }}</b>
        <small>{{ signal.unit }}</small>
      </div>
      <span class="row trend" :class="signal.trend.direction" :title="change">
        <TrendingUp v-if="signal.trend.direction === 'up'" />
        <TrendingDown v-else-if="signal.trend.direction === 'down'" />
        <Minus v-else />
        {{ signal.trend.change_rate === null ? '静态' : pct(Math.abs(signal.trend.change_rate)) }}
        <small v-if="!compact">{{ period(signal.trend.period) }}</small>
      </span>
    </div>
    <div v-if="compact" class="visual">
      <slot name="visual">
        <small :class="signal.state">{{ signal.state_label }}</small>
        <ThresholdRuler :signal="signal" compact />
      </slot>
    </div>
    <ThresholdRuler v-else :signal="signal" />
    <div class="between meaning" v-if="!compact">
      <small>{{ signal.plain_meaning }}</small>
      <ChevronRight />
    </div>
  </button>
</template>
<style scoped lang="scss">
.signal {
  text-align: left;
  display: flex;
  width: 100%;
  font-size: 15px;
  justify-content: space-between;
  &:hover {
    border-color: #98bbb1;
    background: #fbfdfc;
  }
  .metric-icon {
    color: var(--primary);
    display: grid;
    place-items: center;
    width: 32px;
    height: 32px;
    border-radius: 9px;
    background: var(--tint);
  }
  .trend {
    font-weight: 650;
    font-size: 13px;
    gap: 5px;
    color: var(--muted);
    &.up {
      color: #b44625;
    }
    &.down {
      color: var(--primary);
    }
  }
  .meaning {
    border-top: 1px solid var(--line);
    padding-top: 10px;
    color: var(--muted);
  }
}
.signal.compact {
  display: grid;
  flex: 1;
  align-content: center;
  grid-template-columns: minmax(186px, 1fr) minmax(0, 35%);
  border-bottom: 1px solid var(--line);
  padding: 11px 0;
  gap: 5px 10px;
  font-size: 14px;
  .row {
    gap: 6px;
    flex-wrap: wrap;
  }
  .metric-icon {
    background: none;
    width: auto;
    height: auto;
  }
  .big {
    font-size: 23px;
    font-weight: 650;
  }
  .reading {
    justify-content: flex-start;
    flex-wrap: wrap;
    gap: 4px 9px;
    .row {
      align-items: baseline;
    }
  }
  .trend {
    align-self: center;
    gap: 4px;
    font-size: 12px;
    svg {
      width: 15px;
      height: 15px;
      align-self: center;
      stroke-width: 2;
    }
  }
  .visual {
    grid-area: 1 / 2 / span 2;
    align-self: center;
    text-align: right;
    small {
      font-weight: 550;
      color: var(--tone, var(--muted));
    }
    .scale {
      margin: 8px 0;
    }
  }
  @media (min-width: 758px) and (max-height: 820px) {
    padding-block: 8px;
  }
  &:last-child {
    border-bottom: none;
  }
  &:hover {
    background: #f5faf8;
    box-shadow:
      9px 0 #f5faf8,
      -9px 0 #f5faf8;
    strong {
      color: var(--primary);
    }
  }
}
</style>
