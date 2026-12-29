<script setup lang="ts">
import { computed } from 'vue'
import { ShieldAlert, Clock3, ArrowRight } from '@lucide/vue'
import type { Warning } from '@/types/models'
import { range } from '@/utils/format'
import { useApp } from '@/stores/app'
const app = useApp()
const props = defineProps<{ value: Warning; detail?: boolean }>()
const current = computed(() => props.value.windows.find((w) => w.code === props.value.level))
</script>
<template>
  <section class="banner wrap" :class="value.level">
    <div class="row level">
      <div class="shield"><ShieldAlert /></div>
      <div>
        <small>综合预警等级</small>
        <h2>{{ value.level }} {{ value.label }}</h2>
      </div>
    </div>
    <div class="summary">
      <strong>{{ value.plain_summary }}</strong>
      <div class="row">
        <Clock3 />
        {{ current ? '行动窗口　' + range(current.start, current.end) : '暂无开启的行动窗口' }}
      </div>
    </div>
    <router-link class="btn" :to="app.link('event-warning')" v-if="!detail">
      查看行动窗口
      <ArrowRight />
    </router-link>
    <span v-else class="tag">{{ value.strength }}</span>
  </section>
</template>
<style scoped lang="scss">
.banner {
  border: 1px solid color-mix(in srgb, var(--hue) 45%, white);
  background: color-mix(in srgb, var(--pale) 70%, white);
  border-radius: 14px;
  padding: 20px 24px;
  gap: 20px 26px;
  color: var(--tone);
  position: relative;
  overflow: hidden;
}
.shield {
  border-radius: 50%;
  background: color-mix(in srgb, var(--hue) 17%, white);
  width: 52px;
  height: 52px;
  display: grid;
  place-items: center;
  svg {
    width: 29px;
    height: 29px;
  }
}
h2 {
  font-size: 24px;
  letter-spacing: 0.03em;
}
small {
  color: inherit;
}
.level {
  gap: 13px;
}
.summary {
  flex: 1;
  min-width: min(245px, 100%);
  border-left: 1px solid color-mix(in srgb, var(--hue) 40%, white);
  padding-left: 26px;
  color: var(--ink);
  font-size: 15px;
  line-height: 1.7;
  .row {
    margin-top: 4px;
    color: #675b4f;
    font-size: 13px;
    gap: 6px;
    svg {
      width: 15px;
    }
  }
}
.btn {
  background: var(--tone);
  color: white;
  border: 0;
  min-height: 40px;
  gap: 14px;
  &:hover {
    background: var(--tone);
    color: white;
    filter: brightness(0.92);
  }
}
@media (max-width: 760px) {
  .banner {
    padding: 16px;
    gap: 12px;
  }
  .summary {
    padding: 0;
    border: none;
    flex-basis: 100%;
    font-size: 14px;
  }
  .btn {
    width: 100%;
  }
}
</style>
