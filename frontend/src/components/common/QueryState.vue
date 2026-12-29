<script setup lang="ts">
import { CloudOff } from '@lucide/vue'
import LoadingSkeleton from './LoadingSkeleton.vue'
defineProps<{ loading?: boolean; error?: Error | null; stale?: boolean; layout?: string }>()
defineEmits<{ retry: [] }>()
</script>
<template>
  <div v-if="!loading && error" :class="stale ? 'notice' : 'empty panel'" role="alert">
    <CloudOff />
    <span>{{ error.message }} {{ stale ? ' · 正在显示上次读取的数据' : '' }}</span>
    <button class="btn" @click="$emit('retry')">重试</button>
  </div>
  <div v-if="loading || ($slots.default && (!error || stale))" class="query-body" :aria-busy="!!loading">
    <Transition name="skeleton" type="transition">
      <LoadingSkeleton v-if="loading" :layout="layout || 'text'" />
    </Transition>
    <div v-if="!loading" class="query-result stack data-enter"><slot /></div>
  </div>
</template>
<style scoped>
.query-body {
  position: relative;
  min-width: 0;
}
.skeleton-leave-active {
  position: absolute;
  inset: 0;
  z-index: 1;
  transition: opacity 300ms ease-out;
}
.skeleton-leave-to {
  opacity: 0;
}
</style>
