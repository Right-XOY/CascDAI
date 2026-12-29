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
    :aria-description="compact ? signal.state_label : undefined"
  >
    <div class="between">
      <div class="row">
        <span class="metric-icon"><component :is="icon" /></span>
        <strong>{{ signal.plain_name }}</strong>
        <small v-if="!compact">{{ period(signal.window) }}</small>
      </div>
      <span v-if="!compact" class="tag" :class="signal.state">{{ signal.state_label }}</span>
    </div>
    <div class="between">
      <div class="row">
        <b class="big">{{ num(signal.current_value) }}</b>
        <small>{{ signal.unit }}</small>
      </div>
      <span class="row trend" :class="signal.trend.direction">
        <TrendingUp v-if="signal.trend.direction === 'up'" />
        <TrendingDown v-else-if="signal.trend.direction === 'down'" />
        <Minus v-else />
        {{ signal.trend.change_rate === null ? '静态' : pct(Math.abs(signal.trend.change_rate)) }}
        <small v-if="!compact">{{ period(signal.trend.period) }}</small>
      </span>
    </div>
    <ThresholdRuler :signal="signal" :compact="compact" />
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
  border-bottom: 1px solid var(--line);
  padding: 13px 0 16px;
  gap: 5px;
  font-size: 14px;
  .metric-icon {
    background: none;
    width: auto;
    height: auto;
  }
  .big {
    font-size: 21px;
  }
  .scale {
    margin-top: 4px;
  }
  .trend {
    font-size: 12px;
  }
  &:last-child {
    border-bottom: none;
    padding-bottom: 3px;
  }
  &:hover strong {
    color: var(--primary);
  }
}
</style>
