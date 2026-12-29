<script setup lang="ts">
import { Activity } from '@lucide/vue'
defineProps<{ name: string }>()
</script>
<template>
  <svg
    v-if="['冰崩', '碎屑流', '泥石流', '山洪'].includes(name)"
    class="stage"
    viewBox="0 0 62 46"
    aria-hidden="true"
    fill="currentColor"
    stroke-linejoin="round"
    stroke-linecap="round"
  >
    <g v-if="name === '冰崩'">
      <path opacity=".18" d="M1 39 17 14l8 9L35 6l25 33Z" />
      <path
        opacity=".7"
        d="m2 39 15-25 4 10-4-3-5 11 5-3-5 10Zm17 0 8-13 8-20 10 19-6-3-4-8-3 11 4-2-5 10 1 6Z"
      />
      <path d="m35 6 9 6 6 12-9-5Zm10 18 6 3-3 4-5-3Zm8 8 7 7h-9ZM36 35l4-3 6 7H35Z" />
    </g>
    <g v-else-if="name === '碎屑流'">
      <path opacity=".18" d="M1 39 8 24l8-7 6-12 9 9 8 15 17 10Z" />
      <path opacity=".75" d="M1 39 8 24l8-7 6-12-1 13-8 12 3-1-3 10Zm22-29 4 7-4 6-1 9-7 5 3-10 4-6Z" />
      <path
        d="m29 9 6 3-2 6-5-3Zm10 9 5 3-2 4-5-1Zm-9 2 4 1 2 6-7 2-3-4Zm13 8 5 1 2 4-7 1-3-3Zm-12 5 6-3 5 6-3 3H28Zm-11 6 5-6 3 2-3 4Zm23-1 6-3 6 4Zm9-7 3-3 3 2-1 3Z"
      />
    </g>
    <g v-else-if="name === '泥石流'">
      <path opacity=".18" d="M1 32 16 9l9 5L35 3l24 27-28 8Z" />
      <path
        opacity=".72"
        d="M1 32 16 9l-1 8-5 8 6-4-5 8ZM21 19 35 3l-5 11-5 1-2 5Zm20-5 10 5 8 11-10-4-5-6Z"
      />
      <path
        d="M32 14c12 8-17 9-18 15s24 3 7 12H8c19-10-6-3-2-10 4-8 32-9 26-17Zm3 8c-21 11 19 0 24 17H32c14-9-27-7 3-17Z"
      />
      <path d="m36 18 3-2 3 3-4 2ZM24 26l4-2 3 2-4 2Zm18 2 3-3 3 3-4 1Z" />
    </g>
    <g v-else>
      <path opacity=".22" d="M2 30 14 12l8 10L35 4l24 26Z" />
      <path
        opacity=".74"
        d="M2 30 14 12l3 8-3-2-5 10Zm14-2L35 4l7 14-7-8-3 9-3-1-5 9Zm22-12 7 6 6 8-7-2Z"
      />
      <path
        fill="none"
        stroke="currentColor"
        stroke-width="3"
        d="M3 32q6 4 12 0t12 0 12 0 12 0 8 0M6 39q6 4 12 0t12 0 12 0 12 0"
      />
    </g>
  </svg>
  <Activity v-else aria-hidden="true" />
</template>
<style scoped>
.stage {
  width: min(48px, 85%);
  height: 39px;
  flex-shrink: 0;
}
@media (max-width: 1290px) {
  .stage {
    height: 33px;
  }
}
</style>
