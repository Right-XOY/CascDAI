<script setup lang="ts">
import { computed } from 'vue'
import { ShieldAlert, Clock3, ArrowRight } from '@lucide/vue'
import type { Warning } from '@/types/models'
import { range } from '@/utils/format'
import { useApp } from '@/stores/app'
const app = useApp()
const props = defineProps<{ value: Warning; detail?: boolean }>()
const current = computed(() => props.value.windows.find((w) => w.active && w.code === props.value.level))
</script>
<template>
  <section class="banner wrap" :class="value.level">
    <svg v-if="!detail" aria-hidden="true" class="contours" viewBox="0 0 440 120" fill="none">
      <path
        v-for="i in 34"
        :key="i"
        d="M-32 150C35 72 63 167 142 86S223 102 292 28 416 47 474 -50"
        :transform="`translate(${i * 5 - 90} ${i * 5 - 86})`"
      />
    </svg>
    <div class="row level">
      <div class="shield"><ShieldAlert /></div>
      <div>
        <small>综合预警等级</small>
        <h2>{{ value.level }} {{ value.label }}</h2>
      </div>
    </div>
    <div class="summary">
      <strong v-if="detail">{{ value.plain_summary }}</strong>
      <div class="row">
        <Clock3 />
        {{ current ? '行动窗口' : '暂无开启的行动窗口' }}
        <span v-if="current">{{ range(current.start, current.end) }}</span>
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
  border: 1px solid color-mix(in srgb, var(--hue) 42%, white);
  background: color-mix(in srgb, var(--pale) 76%, white);
  border-radius: 13px;
  padding: 19px 24px;
  gap: 20px 26px;
  color: var(--tone);
  position: relative;
  isolation: isolate;
  overflow: hidden;
  &.L2 {
    --tone: #bd4c0e;
    --pale: #fff0de;
  }
}
.contours {
  position: absolute;
  pointer-events: none;
  z-index: -1;
  width: min(46%, 530px);
  height: 100%;
  right: 0;
  stroke: var(--hue);
  stroke-width: 0.85;
  opacity: 0.32;
  mask-image: linear-gradient(90deg, transparent, black 54%);
  overflow: visible;
}
.shield {
  border-radius: 50%;
  background: color-mix(in srgb, var(--hue) 23%, white);
  width: 54px;
  height: 54px;
  display: grid;
  place-items: center;
  svg {
    width: 30px;
    height: 30px;
    stroke-width: 2;
  }
}
h2 {
  font-size: 26px;
  line-height: 1.23;
  margin-top: 2px;
}
small {
  color: color-mix(in srgb, var(--tone) 79%, var(--ink));
  font-weight: 600;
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
  font-size: 16px;
  line-height: 1.7;
  strong + .row {
    margin-top: 4px;
  }
  .row {
    color: #665d54;
    font-size: 13px;
    gap: 6px;
    span {
      font-weight: 550;
      margin-left: 4px;
    }
    svg {
      width: 15px;
    }
  }
}
.btn {
  background: var(--tone);
  color: white;
  border: 0;
  min-height: 42px;
  gap: 12px;
  padding-inline: 17px;
  font-size: 14px;
  &:hover {
    background: var(--tone);
    color: white;
    filter: brightness(0.92);
  }
}
@media (max-width: 1100px) {
  .banner {
    padding: 16px 18px;
    gap: 16px;
  }
  .summary {
    padding-left: 16px;
    font-size: 14px;
  }
}
@media (min-width: 758px) and (max-height: 820px) {
  .banner {
    padding-block: 12px;
  }
}
@media (max-width: 740px), (901px <= width < 960px) {
  .banner {
    display: grid;
    grid-template-columns: 1fr auto;
    padding: 16px;
    gap: 13px 5px;
  }
  .contours {
    top: -22%;
    width: 75%;
    mask-image: linear-gradient(210deg, black, transparent 70%);
  }
  .level {
    gap: 9px;
  }
  h2 {
    font-size: 22px;
  }
  .shield {
    width: 43px;
    height: 43px;
    svg {
      width: 24px;
      height: 24px;
    }
  }
  .summary {
    grid-area: 2 / 1 / auto / -1;
    min-width: 0;
    padding: 0;
    border: none;
    .row {
      flex-wrap: wrap;
      gap: 4px;
      font-size: 12px;
    }
  }
  .btn {
    font-size: 13px;
    gap: 6px;
    padding-inline: 10px;
  }
}
@media (max-width: 365px) {
  .shield,
  .btn svg {
    display: none;
  }
}
</style>
