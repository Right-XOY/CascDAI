<script setup lang="ts">
import { CloudOff } from '@lucide/vue'
defineProps<{ loading?: boolean; error?: Error | null; stale?: boolean }>()
defineEmits<{ retry: [] }>()
</script>
<template>
  <div v-if="loading" role="status" aria-label="正在读取数据" class="skeleton"></div>
  <div v-else-if="error" :class="stale ? 'notice' : 'empty panel'" role="alert">
    <CloudOff />
    <span>{{ error.message }} {{ stale ? ' · 正在显示上次读取的数据' : '' }}</span>
    <button class="btn" @click="$emit('retry')">重试</button>
  </div>
</template>
