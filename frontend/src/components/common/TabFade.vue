<script setup lang="ts">
defineProps<{ active: string }>()

function fadeIn(element: Element) {
  // QueryState applies data-enter itself when its data is ready.
  if (!element.querySelector('.query-body')) element.classList.add('data-enter')
}
</script>

<template>
  <Transition :css="false" @enter="fadeIn">
    <div :key="active" class="tab-content"><slot /></div>
  </Transition>
</template>

<style scoped>
.tab-content.data-enter,
.tab-content :deep(.query-result.data-enter) {
  animation-duration: 150ms;
}
.tab-content :deep(.skeleton-leave-active) {
  display: none;
}
</style>
