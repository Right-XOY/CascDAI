<script setup lang="ts">
import { useId } from 'vue'
import { ChartSpline, Ruler } from '@lucide/vue'

const showTrends = defineModel<boolean>({ required: true })
const filterId = useId()
</script>

<template>
  <div class="modes" role="group" aria-label="信号显示方式">
    <svg class="liquid" viewBox="0 0 216 80" aria-hidden="true">
      <defs>
        <filter
          :id="filterId"
          x="-25%"
          y="-50%"
          width="150%"
          height="200%"
          color-interpolation-filters="sRGB"
        >
          <feGaussianBlur stdDeviation="10" />
          <feColorMatrix type="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 24 -11.5" />
        </filter>
      </defs>
      <g :filter="`url(#${filterId})`">
        <circle cx="40" cy="40" r="39" :class="{ selected: showTrends }" />
        <circle cx="176" cy="40" r="39" :class="{ selected: !showTrends }" />
        <!-- With the 10px blur the moving drop joins either circle at about 60px between centers. -->
        <circle class="drop" cx="40" cy="40" r="15" :class="{ right: !showTrends }" />
      </g>
    </svg>
    <button type="button" :aria-pressed="showTrends" @click="showTrends = true">
      <ChartSpline />
      近期走势
    </button>
    <button type="button" :aria-pressed="!showTrends" @click="showTrends = false">
      <Ruler />
      阈值标尺
    </button>
  </div>
</template>

<style scoped lang="scss">
.modes {
  position: relative;
  display: flex;
  align-self: center;
  justify-content: space-between;
  width: min(216px, 100%);
}
.liquid {
  position: absolute;
  inset: 0;
  width: 100%;
  pointer-events: none;
  overflow: visible;
  fill: #eaf3f0;
  .selected,
  .drop {
    fill: var(--primary);
  }
  .right {
    transform: translateX(136px);
  }
}
button {
  position: relative;
  width: calc(100% * 80 / 216);
  aspect-ratio: 1;
  border-radius: 50%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  color: #173c36;
  font-size: 13px;
  font-weight: 600;
  &[aria-pressed='true'] {
    color: white;
  }
  svg {
    width: 21px;
    height: 21px;
  }
  &:hover svg {
    transform: scale(1.1);
  }
}
@media (prefers-reduced-motion: no-preference) {
  $travel: 580ms;
  $midpoint: $travel * 0.5;
  .drop {
    transition: transform $travel cubic-bezier(0.33, 0.22, 0.67, 0.78);
  }
  circle:not(.drop) {
    transition: fill 120ms cubic-bezier(0.75, 0, 0.25, 1) ($midpoint - 60ms);
  }
  // Switch text color while the drop is between the two circles.
  button {
    transition: color 0s ($midpoint - 8ms);
    &[aria-pressed='true'] {
      transition-delay: $midpoint + 8ms;
    }
  }
  button svg {
    transition: transform 160ms ease-out;
  }
}
@media (prefers-reduced-motion: reduce) {
  .modes * {
    transition-property: none;
  }
}
</style>
