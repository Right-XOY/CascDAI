<script setup lang="ts">
defineProps<{ count: number; size: number }>()
const page = defineModel<number>({ required: true })
</script>
<template>
  <div v-if="count > size" class="wrap" style="justify-content: flex-end; margin-top: 14px">
    <button class="btn" @click="page--" :disabled="page <= 1">上一页</button>
    <span>{{ page }} / {{ Math.ceil(count / size) }}</span>
    <button class="btn" @click="page++" :disabled="page * size >= count">下一页</button>
  </div>
</template>
